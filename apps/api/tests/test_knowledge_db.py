"""Searching company files (E7-3 to E7-5) against a real PostgreSQL with pgvector: the right file and
place is found; only files this person may see, in this company, are searched (in the query and in
the database itself); a new version or a delete replaces the pieces in the same transaction; and
search still works by words while the meaning numbers are missing. All files are made up."""

import uuid

import asyncpg
import httpx
import pytest

from c2c_api.modules.knowledge import chunks, embed, index
from tests.conftest import TestUser
from tests.test_business_db import _join
from tests.test_files_db import _add, _company, _docx, stored  # noqa: F401 - stored is a fixture

pytestmark = pytest.mark.db

HANDBOOK = (
    "Leave policy. Every employee has 25 days of paid holiday a year.\n\n"
    "Sick leave is 10 days a year and needs a doctor's note after three days."
)
SALARIES = "Salary bands for 2027: analysts 40,000 to 55,000; managers 60,000 to 80,000."


async def _search(client, who: TestUser, org: str, q: str) -> dict:  # type: ignore[no-untyped-def]
    r = await client.get(f"/v1/orgs/{org}/knowledge/search", params={"q": q}, headers=who.headers)
    assert r.status_code == 200, r.text
    return r.json()


async def test_finds_the_right_file_and_place(client, admin_conn, stored) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    owner = TestUser("kn-owner")
    org = await _company(client, admin_conn, owner, "Knowledge Co")
    assert (await _add(client, owner, org, "handbook.txt", HANDBOOK.encode())).status_code == 201
    assert (await _add(client, owner, org, "policy.docx", _docx(), folder="HR")).status_code == 201
    assert (await _add(client, owner, org, "menu.txt", b"Lunch is soup and bread on Fridays.")).status_code == 201

    found = await _search(client, owner, org, "How many days of sick leave do I get?")
    top = found["items"][0]
    assert top["name"] in {"handbook.txt", "policy.docx"} and "Sick leave" in top["content"]
    assert top["by_meaning"] and top["by_words"]
    assert found["pending"] == 0  # numbers were filled in after each upload
    assert "menu.txt" not in {h["name"] for h in found["items"]}
    assert (await _search(client, owner, org, "zebra migration routes"))["items"] == []

    numbers = await admin_conn.fetch(
        "SELECT embedding_model, extensions.vector_dims(embedding) AS dims FROM c2c.knowledge_chunks WHERE org_id = $1",
        uuid.UUID(org),
    )
    assert numbers and {(r["embedding_model"], r["dims"]) for r in numbers} == {("fake-words-1024", 1024)}


async def test_only_what_this_person_may_see(client, admin_conn, app_conn, stored) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    owner, employee, stranger = TestUser("kn-own"), TestUser("kn-emp"), TestUser("kn-str")
    org = await _company(client, admin_conn, owner, "Search Access Co")
    other = await _company(client, admin_conn, stranger, "Search Other Co")
    await _join(client, owner, org, employee, "standard_employee")
    await _add(client, owner, org, "handbook.txt", HANDBOOK.encode())
    secret = (await _add(client, owner, org, "salaries.txt", SALARIES.encode(), restricted=True)).json()["id"]
    await _add(client, stranger, other, "their-salaries.txt", b"Salary bands at another company: 99,999.")

    q = "salary bands for managers"
    assert {h["name"] for h in (await _search(client, owner, org, q))["items"]} >= {"salaries.txt"}
    assert "salaries.txt" not in {h["name"] for h in (await _search(client, employee, org, q))["items"]}
    assert {h["name"] for h in (await _search(client, stranger, other, q))["items"]} == {"their-salaries.txt"}
    r = await client.get(f"/v1/orgs/{org}/knowledge/search", params={"q": q}, headers=stranger.headers)
    assert r.status_code == 404  # not a member: the company is not even confirmed to exist

    # Restricting and opening a file changes what is found at once.
    base = f"/v1/orgs/{org}/files"
    await client.patch(f"{base}/{secret}", json={"restricted": False}, headers=owner.headers)
    assert "salaries.txt" in {h["name"] for h in (await _search(client, employee, org, q))["items"]}
    await client.patch(f"{base}/{secret}", json={"restricted": True}, headers=owner.headers)
    assert "salaries.txt" not in {h["name"] for h in (await _search(client, employee, org, q))["items"]}

    # The database refuses the same things by itself.
    async def as_(who: TestUser, in_org: str, sql: str, *args: object) -> object:
        async with app_conn.transaction():
            await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(who.id))
            await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", in_org)
            return await app_conn.fetchval(sql, *args)

    count = "SELECT count(*) FROM c2c.knowledge_chunks"
    assert await as_(owner, org, count) == 2
    assert await as_(employee, org, count) == 1
    assert await as_(stranger, org, count) == 0
    assert await as_(stranger, other, count) == 1
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await as_(
            employee,
            org,
            "INSERT INTO c2c.knowledge_chunks (document_id, org_id, position, content) VALUES ($1, $2, 99, 'planted')",
            uuid.UUID(secret),
            uuid.UUID(org),
        )
    # Filled numbers cannot be changed, not even by the owner: only empty ones can be filled.
    changed = await as_(
        owner,
        org,
        "WITH u AS (UPDATE c2c.knowledge_chunks SET embedding = embedding WHERE embedding IS NOT NULL RETURNING 1)"
        " SELECT count(*) FROM u",
    )
    assert changed == 0
    # An employee cannot delete pieces, even of a file they can see.
    delete_all = "WITH d AS (DELETE FROM c2c.knowledge_chunks RETURNING 1) SELECT count(*) FROM d"
    deleted = await as_(employee, org, delete_all)
    assert deleted == 0


async def test_new_version_and_delete_replace_the_pieces(client, admin_conn, stored) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    owner, employee = TestUser("kn-ver"), TestUser("kn-ver-emp")
    org = await _company(client, admin_conn, owner, "Versions Co")
    await _join(client, owner, org, employee, "standard_employee")
    file_id = (await _add(client, owner, org, "prices.txt", b"Tea costs 4 dollars.")).json()["id"]
    base = f"/v1/orgs/{org}/files/{file_id}"

    async def put(who: TestUser, data: bytes) -> httpx.Response:
        return await client.put(f"{base}/content", content=data, headers=who.headers)

    assert (await put(employee, b"Coffee")).status_code == 403
    r = await put(owner, b"Coffee costs 5 dollars now.")
    assert r.status_code == 200, r.text
    assert (r.json()["version"], r.json()["size_bytes"]) == (2, 27)
    assert set(stored) == {f"{org}/{file_id}/v2"}  # the old copy is gone once the new one is saved
    assert (await client.get(f"{base}/content", headers=owner.headers)).content == b"Coffee costs 5 dollars now."

    detail = (await client.get(base, headers=owner.headers)).json()
    assert [v["version"] for v in detail["versions"]] == [2, 1] and "Coffee" in detail["parts"][0]["content"]
    assert (await _search(client, owner, org, "tea"))["items"] == []
    assert [h["name"] for h in (await _search(client, owner, org, "coffee"))["items"]] == ["prices.txt"]

    # The new version must be the same kind of file as its name says.
    r = await put(owner, _docx())
    assert r.status_code == 422
    assert (await client.get(base, headers=owner.headers)).json()["version"] == 2

    assert (await client.delete(base, headers=owner.headers)).status_code == 204
    for table in ("knowledge_chunks", "knowledge_document_parts", "knowledge_document_versions"):
        left = await admin_conn.fetchval(f"SELECT count(*) FROM c2c.{table} WHERE document_id = $1", uuid.UUID(file_id))  # noqa: S608
        assert left == 0, table
    assert stored == {}


async def test_a_failed_version_keeps_the_old_one(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    owner = TestUser("kn-fail")
    org = await _company(client, admin_conn, owner, "Version Fail Co")
    file_id = (await _add(client, owner, org, "plan.txt", b"Plan A: open in March.")).json()["id"]

    async def boom(*_: object) -> int:
        raise RuntimeError("database went away")

    monkeypatch.setattr(index, "store", boom)
    with pytest.raises(RuntimeError):
        await client.put(f"/v1/orgs/{org}/files/{file_id}/content", content=b"Plan B", headers=owner.headers)
    monkeypatch.undo()
    detail = (await client.get(f"/v1/orgs/{org}/files/{file_id}", headers=owner.headers)).json()
    assert detail["version"] == 1 and "Plan A" in detail["parts"][0]["content"]
    assert set(stored) == {f"{org}/{file_id}"}
    assert [h["name"] for h in (await _search(client, owner, org, "march"))["items"]] == ["plan.txt"]


async def test_search_works_while_numbers_are_missing(client, admin_conn, stored, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    """The free allowance is used up: files are still added and found by their words, and the
    numbers are filled in once the allowance is back."""

    async def refused(self: object, texts: list[str]) -> None:
        return None

    monkeypatch.setattr(embed.FakeEmbedder, "embed", refused)
    owner = TestUser("kn-limit")
    org = await _company(client, admin_conn, owner, "Limit Co")
    rules = b"Parking is free after six in the evening."
    assert (await _add(client, owner, org, "rules.txt", rules)).status_code == 201
    found = await _search(client, owner, org, "is parking free in the evening?")
    assert [h["name"] for h in found["items"]] == ["rules.txt"]
    assert (found["items"][0]["by_meaning"], found["items"][0]["by_words"], found["pending"]) == (False, True, 1)

    monkeypatch.undo()
    await _search(client, owner, org, "parking")  # starts filling in what is missing
    assert (await _search(client, owner, org, "parking"))["pending"] == 0


def test_pieces_keep_their_place_and_overlap() -> None:
    text = " ".join(f"Sentence number {n} is here." for n in range(400))
    pieces = chunks.split([("Page 1", text), ("Page 2", "Short page."), ("Page 3", "   ")])
    assert {p.label for p in pieces} == {"Page 1", "Page 2"}
    page1 = [p.content for p in pieces if p.label == "Page 1"]
    assert len(page1) > 5 and all(len(p) <= chunks.SIZE for p in page1)
    assert all(p.endswith(".") for p in page1)  # cut at a sentence end
    for a, b in zip(page1, page1[1:], strict=False):
        assert b[:30] in a  # each piece starts inside the one before
    assert "Sentence number 399 is here." in page1[-1]


async def test_cloudflare_numbers_are_checked_and_counted(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from c2c_api.ai import gateway

    counter = gateway.MemoryUsageCounter()
    fake_gateway = gateway.Gateway(
        provider=gateway.FakeProvider(), model_large="l", model_small="s", daily_unit_limit=100, counter=counter
    )
    monkeypatch.setattr(embed, "get_gateway", lambda: fake_gateway)
    answers: list[httpx.Response] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/ai/v1/embeddings")
        return answers.pop(0)

    e = embed.CloudflareEmbedder("acct", "token", "@cf/baai/bge-m3", transport=httpx.MockTransport(handler))
    answers.append(httpx.Response(200, json={"data": [{"embedding": [0.1] * 1024}], "usage": {"prompt_tokens": 1000}}))
    assert len((await e.embed(["hello"]) or [[]])[0]) == 1024
    assert round(await counter.used_today(), 3) == 1.075
    answers.append(httpx.Response(200, json={"data": [{"embedding": [0.1] * 768}]}))
    assert await e.embed(["hello"]) is None  # wrong size: never stored
    answers.append(httpx.Response(429, json={"errors": [{"code": 4006}]}))
    assert await e.embed(["hello"]) is None  # allowance used up: try later
    assert await e.embed(["hello"]) is None and answers == []  # refused a moment ago: not asked again
    monkeypatch.setattr(embed, "REFUSED_PAUSE", 0.0)
    e._refused_until = 0.0
    await counter.add(100)
    assert await e.embed(["hello"]) is None and answers == []  # our own cap: not even asked


async def test_filling_has_its_own_small_daily_share(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from c2c_api.ai import gateway
    from c2c_api.core.config import get_settings

    fake_gateway = gateway.Gateway(
        provider=gateway.FakeProvider(), model_large="l", model_small="s", daily_unit_limit=10_000,
        counter=gateway.MemoryUsageCounter(),
    )  # fmt: skip
    share = gateway.MemoryUsageCounter()
    monkeypatch.setattr(embed, "get_gateway", lambda: fake_gateway)
    monkeypatch.setattr(embed, "fill_counter", lambda: share)
    monkeypatch.setattr(get_settings(), "ai_embedding_fill_daily_units", 1.0)
    asked: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(1)
        return httpx.Response(200, json={"data": [{"embedding": [0.1] * 1024}], "usage": {"prompt_tokens": 1000}})

    e = embed.CloudflareEmbedder("acct", "token", "@cf/baai/bge-m3", transport=httpx.MockTransport(handler))
    assert await e.embed(["piece"], fill=True) is not None  # 1.075 units: the share of 1 is now used
    assert round(await share.used_today(), 3) == 1.075
    assert await e.embed(["piece"], fill=True) is None and len(asked) == 1  # the share is used: wait
    assert await e.embed(["a question"]) is not None and len(asked) == 2  # questions still go
    assert round(await share.used_today(), 3) == 1.075  # and do not count in the share
    assert round(await fake_gateway.counter.used_today(), 3) == 2.15  # both count in the daily units
