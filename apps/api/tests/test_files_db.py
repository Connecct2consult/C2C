"""Company files (E7-1, E7-2) against a real PostgreSQL: who may see, add, restrict and delete; what
is refused; virus scanning; and that nothing is half saved. Storage is held in memory here (the
browser test uses the real one). All files are made up in this test."""

import asyncio
import io
import struct
import uuid
import zipfile
from urllib.parse import quote

import asyncpg
import pytest

from c2c_api.core import storage
from c2c_api.core.config import get_settings
from c2c_api.modules.files import checks, extract
from tests.conftest import TestUser
from tests.test_business_db import _join, _org

pytestmark = pytest.mark.db


@pytest.fixture
def stored(monkeypatch) -> dict[str, bytes]:  # type: ignore[no-untyped-def]
    """Storage in memory, and no virus scanner, whatever this computer's own settings say."""
    files: dict[str, bytes] = {}

    async def put(path: str, data: bytes) -> None:
        files[path] = data

    async def get(path: str) -> bytes:
        return files[path]

    async def remove(path: str) -> None:
        files.pop(path, None)

    monkeypatch.setattr(storage, "configured", lambda: True)
    monkeypatch.setattr(storage, "put", put)
    monkeypatch.setattr(storage, "get", get)
    monkeypatch.setattr(storage, "remove", remove)
    monkeypatch.setattr(get_settings(), "clamav_host", None)
    return files


async def _company(client, admin_conn, owner: TestUser, name: str, *, made_up: bool = True) -> str:  # type: ignore[no-untyped-def]
    org = await _org(client, owner, name)
    if made_up:
        await admin_conn.execute(
            "INSERT INTO c2c.ai_test_organizations (org_id, note) VALUES ($1, 'test')", uuid.UUID(org)
        )
    return str(org)


async def _add(client, who: TestUser, org: str, name: str, data: bytes, folder: str = "", restricted: bool = False):  # type: ignore[no-untyped-def]
    return await client.post(
        f"/v1/orgs/{org}/files",
        content=data,
        headers={
            **who.headers,
            "X-File-Name": quote(name),
            "X-File-Folder": quote(folder),
            "X-File-Restricted": str(restricted).lower(),
        },
    )


def _docx() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph("Leave policy: 25 days a year.")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Sick leave", "10 days"
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _xlsx() -> bytes:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Costs"
    sheet.append(["Rent", 1200])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _picture(fmt: str, words: str = "") -> bytes:
    """A white picture, with large black words if given."""
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (900, 160), "white")
    if words:
        ImageDraw.Draw(image).text((20, 40), words, fill="black", font=ImageFont.load_default(size=56))
    out = io.BytesIO()
    image.save(out, fmt)
    return out.getvalue()


def _scanned_pdf(words: str) -> bytes:
    """A PDF whose only page is a picture of the words, as a scanner makes it: no text in it."""
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.image(io.BytesIO(_picture("PNG", words)), x=10, y=10, w=190)
    return bytes(pdf.output())


def _pdf() -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_font("helvetica", size=12)
    for words in ("First page words", "Second page words"):
        pdf.add_page()
        pdf.cell(text=words)
    return bytes(pdf.output())


async def test_add_read_download_and_delete(client, admin_conn, stored) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("file-owner")
    org = await _company(client, admin_conn, owner, "Files Co")
    texts = {}
    for name, data in {
        "Policy ü.docx": _docx(),
        "costs.xlsx": _xlsx(),
        "report.pdf": _pdf(),
        "list.csv": b"name,amount\nTea,4\n",
        "note.txt": "Café opens at 9".encode("cp1252"),
    }.items():
        r = await _add(client, owner, org, name, data, folder="Policies")
        assert r.status_code == 201, r.text
        f = r.json()
        assert (f["name"], f["folder"], f["size_bytes"]) == (name, "Policies", len(data))
        assert (f["scan_status"], f["text_status"]) == ("not_scanned", "ready")
        texts[f["kind"]] = (await client.get(f"/v1/orgs/{org}/files/{f['id']}", headers=owner.headers)).json()["parts"]
        r = await client.get(f"/v1/orgs/{org}/files/{f['id']}/content", headers=owner.headers)
        assert r.content == data
        assert r.headers["content-disposition"].startswith("attachment;")
        assert quote(name) in r.headers["content-disposition"]
        assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    assert "25 days" in texts["docx"][0]["content"] and "Sick leave | 10 days" in texts["docx"][0]["content"]
    assert texts["xlsx"] == [{"label": "Sheet Costs", "content": "Rent | 1200"}]
    assert [p["label"] for p in texts["pdf"]] == ["Page 1", "Page 2"] and "Second" in texts["pdf"][1]["content"]
    assert texts["txt"][0]["content"] == "Café opens at 9"

    page = (await client.get(f"/v1/orgs/{org}/files", params={"q": "REPORT"}, headers=owner.headers)).json()
    assert [f["name"] for f in page["items"]] == ["report.pdf"] and page["total"] == 1
    assert page["folders"] == ["Policies"] and page["uploads"]["state"] == "open"
    assert page["uploads"]["used_bytes"] == sum(len(d) for d in stored.values())

    r = await _add(client, owner, org, "REPORT.pdf", _pdf(), folder="policies")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "file_exists")
    assert len(stored) == 5  # the refused copy was not stored

    file_id = page["items"][0]["id"]
    assert (await client.delete(f"/v1/orgs/{org}/files/{file_id}", headers=owner.headers)).status_code == 204
    assert (await client.get(f"/v1/orgs/{org}/files/{file_id}", headers=owner.headers)).status_code == 404
    assert f"{org}/{file_id}" not in stored
    left = await admin_conn.fetchval(
        "SELECT count(*) FROM c2c.knowledge_document_parts WHERE document_id = $1", uuid.UUID(file_id)
    )
    assert left == 0
    rows = await admin_conn.fetch(
        "SELECT action, metadata::text AS m FROM c2c.audit_logs WHERE org_id = $1 AND action LIKE 'files.%'",
        uuid.UUID(org),
    )
    assert {"files.added", "files.downloaded", "files.deleted"} <= {r["action"] for r in rows}
    assert not any("report" in r["m"] or "Policies" in r["m"] for r in rows)  # ids only, never names


async def test_who_may_see_and_change_files(client, admin_conn, app_conn, stored) -> None:  # type: ignore[no-untyped-def]
    owner, employee, stranger = TestUser("file-own"), TestUser("file-emp"), TestUser("file-str")
    org = await _company(client, admin_conn, owner, "Access Co")
    other = await _company(client, admin_conn, stranger, "Other Co")
    await _join(client, owner, org, employee, "standard_employee")
    shared = (await _add(client, owner, org, "handbook.txt", b"Everyone may read this")).json()["id"]
    secret = (await _add(client, owner, org, "salaries.txt", b"Managers only", restricted=True)).json()["id"]
    base = f"/v1/orgs/{org}/files"

    seen = (await client.get(base, headers=employee.headers)).json()
    assert [f["id"] for f in seen["items"]] == [shared] and seen["total"] == 1
    assert (await client.get(f"{base}/{shared}/content", headers=employee.headers)).status_code == 200
    for path in (f"{base}/{secret}", f"{base}/{secret}/content"):
        assert (await client.get(path, headers=employee.headers)).status_code == 404
    assert (await _add(client, employee, org, "mine.txt", b"hello")).status_code == 403
    assert (await client.delete(f"{base}/{shared}", headers=employee.headers)).status_code == 403
    r = await client.patch(f"{base}/{shared}", json={"restricted": True}, headers=employee.headers)
    assert r.status_code == 403

    # Another company: not through its own address, nor through this company's.
    for who_org in (org, other):
        r = await client.get(f"/v1/orgs/{who_org}/files/{shared}/content", headers=stranger.headers)
        assert r.status_code == 404
        assert (await client.delete(f"/v1/orgs/{who_org}/files/{shared}", headers=stranger.headers)).status_code == 404

    # The database refuses the same things by itself.
    async def sees(who: TestUser, in_org: str) -> list[tuple[int, int]]:
        async with app_conn.transaction():
            await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(who.id))
            await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", in_org)
            return [
                await app_conn.fetchval("SELECT count(*) FROM c2c.knowledge_documents"),
                await app_conn.fetchval("SELECT count(*) FROM c2c.knowledge_document_parts"),
            ]

    assert await sees(owner, org) == [2, 2]
    assert await sees(employee, org) == [1, 1]
    assert await sees(stranger, org) == [0, 0]
    assert await sees(stranger, other) == [0, 0]
    async with app_conn.transaction():
        await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(employee.id))
        await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", org)
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app_conn.execute(
                "INSERT INTO c2c.knowledge_document_parts (document_id, org_id, position, content)"
                " VALUES ($1, $2, 99, 'planted')",
                uuid.UUID(shared),
                uuid.UUID(org),
            )

    # Restricting a file takes it away at once; giving it back works too.
    r = await client.patch(f"{base}/{shared}", json={"restricted": True, "folder": " HR "}, headers=owner.headers)
    assert (r.json()["restricted"], r.json()["folder"]) == (True, "HR")
    assert (await client.get(f"{base}/{shared}", headers=employee.headers)).status_code == 404
    assert (await client.get(base, headers=employee.headers)).json()["folders"] == []
    await client.patch(f"{base}/{shared}", json={"restricted": False}, headers=owner.headers)
    assert (await client.get(f"{base}/{shared}", headers=employee.headers)).status_code == 200


async def test_real_clients_cannot_upload_without_a_scanner(client, admin_conn, stored) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("file-real")
    org = await _company(client, admin_conn, owner, "Real Client Co", made_up=False)
    r = await _add(client, owner, org, "a.txt", b"hello")
    assert (r.status_code, r.json()["error"]["code"]) == (403, "uploads_closed")
    assert (await client.get(f"/v1/orgs/{org}/files", headers=owner.headers)).json()["uploads"]["state"] == "no_scanner"
    assert stored == {}


async def test_virus_scan(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """The real protocol against a stand-in scanner that calls files containing 'BAD' infected."""

    async def scanner(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        assert await reader.readexactly(10) == b"zINSTREAM\0"
        data = b""
        while size := struct.unpack("!I", await reader.readexactly(4))[0]:
            data += await reader.readexactly(size)
        writer.write(b"stream: Test.Virus FOUND\0" if b"BAD" in data else b"stream: OK\0")
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(scanner, "127.0.0.1", 0)
    monkeypatch.setattr(get_settings(), "clamav_host", "127.0.0.1")
    monkeypatch.setattr(get_settings(), "clamav_port", server.sockets[0].getsockname()[1])
    owner = TestUser("file-scan")
    org = await _company(client, admin_conn, owner, "Scan Co", made_up=False)  # a real client may, now
    r = await _add(client, owner, org, "big.txt", b"fine " * 40_000)  # more than one chunk
    assert (r.status_code, r.json().get("scan_status")) == (201, "clean")
    r = await _add(client, owner, org, "bad.txt", b"BAD")
    assert (r.status_code, r.json()["error"]["code"]) == (422, "file_infected")
    server.close()
    await server.wait_closed()
    r = await _add(client, owner, org, "later.txt", b"hello")  # the scanner is down: refused, not skipped
    assert (r.status_code, r.json()["error"]["code"]) == (503, "scanner_unavailable")
    assert len(stored) == 1


async def test_nothing_is_half_saved_when_storage_fails(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("file-fail")
    org = await _company(client, admin_conn, owner, "Storage Co")
    base = f"/v1/orgs/{org}/files"
    kept = (await _add(client, owner, org, "kept.txt", b"hello")).json()["id"]

    async def down(*_: object) -> None:
        raise storage.StorageUnavailable("File storage is not answering. Please try again.")

    monkeypatch.setattr(storage, "put", down)
    monkeypatch.setattr(storage, "remove", down)
    assert (await _add(client, owner, org, "lost.txt", b"hello")).status_code == 503
    assert (await client.delete(f"{base}/{kept}", headers=owner.headers)).status_code == 503
    assert [f["id"] for f in (await client.get(base, headers=owner.headers)).json()["items"]] == [kept]


async def test_refused_files(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("file-bad")
    org = await _company(client, admin_conn, owner, "Refuse Co")

    def office(*names: str) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for n in names:
                z.writestr(n, "x")
        return out.getvalue()

    parts = ("[Content_Types].xml", "word/document.xml")
    for name, data, code in [
        ("run.exe", b"MZ", "file_type"),
        ("page.html", b"<script>", "file_type"),
        ("noending", b"hello", "file_type"),
        ("empty.txt", b"", "file_empty"),
        ("fake.pdf", b"<html>not a pdf", "file_contents"),
        ("fake.docx", b"PK not really", "file_contents"),
        ("sheet.xlsx", office(*parts), "file_contents"),  # a Word file named as Excel
        ("macro.docx", office(*parts, "word/vbaProject.bin"), "file_macros"),
        ("binary.csv", b"a,b\0c", "file_contents"),
        ("big.txt", b"x" * (checks.MAX_FILE_BYTES + 1), "file_too_large"),
        ("\u202e.txt/..", b"hello", "file_name"),
        ("photo.png", b"GIF89a not a png", "file_contents"),
        ("photo.jpg", _picture("PNG"), "file_contents"),  # a PNG named as JPG
        ("cut.png", _picture("PNG")[:40], "file_contents"),  # the start of a PNG only
    ]:
        r = await _add(client, owner, org, name, data)
        assert (r.status_code, r.json()["error"]["code"]) == (422, code), name
    monkeypatch.setattr(checks, "MAX_UNPACKED_BYTES", 1)  # a small file that unpacks to a huge one
    assert (await _add(client, owner, org, "bomb.docx", _docx())).json()["error"]["code"] == "file_too_large"
    monkeypatch.setattr(checks, "MAX_PIXELS", 100)  # a picture larger than allowed
    assert (await _add(client, owner, org, "huge.png", _picture("PNG"))).json()["error"]["code"] == "file_too_large"
    assert stored == {}
    monkeypatch.setattr("c2c_api.modules.files.router.MAX_COMPANY_FILES", 0)
    assert (await _add(client, owner, org, "one.txt", b"hello")).json()["error"]["code"] == "files_full"


async def test_unreadable_files_are_kept_and_say_so(client, admin_conn, stored) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("file-odd")
    org = await _company(client, admin_conn, owner, "Odd Co")
    broken = (await _add(client, owner, org, "broken.pdf", b"%PDF-1.7 and then nonsense")).json()
    blank = (await _add(client, owner, org, "blank.txt", b"  \n ")).json()
    assert (broken["text_status"], blank["text_status"]) == ("failed", "empty")


def test_names_text_limits_and_a_slow_reader(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    assert checks.clean_name("C:\\secret\\Q3 \u202e report?.pdf") == "Q3 report_.pdf"
    assert checks.clean_folder("  HR \n files ") == "HR files"
    long = extract.extract("txt", ("line of words\n" * 60_000).encode())
    assert long.cut and sum(len(t) for _, t in long.parts) <= extract.MAX_CHARS
    assert max(len(t) for _, t in long.parts) <= extract.PART_CHARS
    monkeypatch.setattr(extract, "SECONDS", 0.001)
    assert extract._run("txt", b"hello").status == "failed"  # stopped, not waited for


async def test_pictures_are_kept_and_read(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """E7-7: PNG and JPG (also named .jpeg) are added like other files; their text is read by text
    recognition, which is replaced here so the test does not need Tesseract."""
    owner = TestUser("file-pic")
    org = await _company(client, admin_conn, owner, "Picture Co")
    monkeypatch.setattr(extract, "_run", lambda kind, data: extract.extract(kind, data))  # in this process
    monkeypatch.setattr(extract.shutil, "which", lambda name: "tesseract")
    monkeypatch.setattr(extract, "_recognise", lambda image: f"Receipt total 42 ({image.size[0]} wide)")
    for name in ("receipt.png", "receipt.jpeg"):
        r = await _add(client, owner, org, name, _picture("PNG" if name.endswith("png") else "JPEG"))
        assert r.status_code == 201, r.text
        body = r.json()
        assert (body["kind"], body["text_status"]) == ({"receipt.png": "png"}.get(name, "jpg"), "ready")
        parts = await admin_conn.fetch(
            "SELECT label, content FROM c2c.knowledge_document_parts WHERE document_id = $1", uuid.UUID(body["id"])
        )
        assert [(p["label"], p["content"]) for p in parts] == [("", "Receipt total 42 (900 wide)")]
    download = await client.get(f"/v1/orgs/{org}/files/{body['id']}/content", headers=owner.headers)
    assert download.headers["content-type"] == "image/jpeg"
    assert download.headers["content-disposition"].startswith("attachment;")  # never shown inside the app


def test_scanned_pages_are_read_and_text_pages_are_not(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    read: list[tuple[int, int]] = []

    def recognise(image):  # type: ignore[no-untyped-def]
        read.append(image.size)
        return "Words from the scan"

    monkeypatch.setattr(extract.shutil, "which", lambda name: "tesseract")
    monkeypatch.setattr(extract, "_recognise", recognise)
    assert extract.extract("pdf", _pdf()).parts == [("Page 1", "First page words"), ("Page 2", "Second page words")]
    assert read == []  # pages with text are never drawn and read again
    assert extract.extract("pdf", _scanned_pdf("ignored here")).parts == [("Page 1", "Words from the scan")]
    assert read[0][0] > 1500  # drawn at 200 dots an inch: an A4 page is about 1650 wide
    monkeypatch.setattr(extract, "OCR_PAGES", 0)
    assert extract.extract("pdf", _scanned_pdf("ignored")).status == "empty"
    # Without Tesseract, scans keep "no text" and pictures cannot be read.
    monkeypatch.undo()
    monkeypatch.setattr(extract.shutil, "which", lambda name: None)
    assert extract.extract("pdf", _scanned_pdf("ignored")).status == "empty"
    with pytest.raises(extract.NoTextReader):
        extract.extract("png", _picture("PNG"))


@pytest.mark.skipif(not __import__("shutil").which("tesseract"), reason="Tesseract is not installed here")
def test_real_text_recognition() -> None:
    """With the real Tesseract (as in the server image), through the limited separate process."""
    picture = extract._run("png", _picture("PNG", "Invoice 7781 paid"))
    assert picture.status == "ready" and "Invoice 7781" in picture.parts[0][1], picture
    scan = extract._run("pdf", _scanned_pdf("Lease ends March 2027"))
    assert scan.status == "ready" and "Lease ends" in scan.parts[0][1], scan
    assert extract._run("png", _picture("PNG")).status == "empty"  # a blank picture
