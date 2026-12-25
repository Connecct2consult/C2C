"""Reads the text out of a file, in a separate program with a time and memory limit.

Uploaded files are untrusted: a broken or hostile one may hang or crash the reader. So the reading
happens in its own short-lived process that gets the file on its input, none of the server's
settings or keys, and is stopped when it takes too long. The server only gets plain text back.

Pictures, and PDF pages that are scans with no text in them, are read by text recognition
(Tesseract, E7-7), started from that same limited process. A server without Tesseract still reads
every other file; its pictures get status "failed".

Run by ``read_text``; as a program: ``python -m c2c_api.modules.files.extract <kind>``.
"""

import asyncio
import io
import json
import os
import shutil
import subprocess  # noqa: S404 - runs only this module
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

MAX_CHARS = 400_000  # per file, about 200 pages
MAX_PARTS = 600
PART_CHARS = 4_000
SECONDS = 30
# Text recognition is slow on the free server (a few seconds a page), so it gets longer, and a PDF
# has at most this many scanned pages read; the rest keep "no text".
OCR_SECONDS = 90
OCR_PAGES = 10
OCR_KINDS = ("pdf", "png", "jpg")
# A page with fewer letters than this is taken to be a scan (some scans carry a page number or a
# stamp as text). The page keeps whichever of the two readings has more words.
_SCAN_CHARS = 10
_OCR_LONGEST_SIDE = 4000
MEMORY_BYTES = 512 * 1024 * 1024
# One at a time: the free server has little memory.
_one_at_a_time = asyncio.Semaphore(1)


@dataclass(frozen=True, slots=True)
class Extracted:
    status: str  # ready | empty | failed
    parts: list[tuple[str, str]]  # (where it was found, text)
    cut: bool = False  # the file has more text than is kept


class NoTextReader(Exception):
    """Tesseract is not installed on this computer."""


def _recognise(image: "Image.Image") -> str:
    """The text Tesseract finds in a picture, in English."""
    from PIL import Image

    exe = shutil.which("tesseract")
    if not exe:
        raise NoTextReader
    image = image.convert("L")
    if max(image.size) > _OCR_LONGEST_SIDE:
        image.thumbnail((_OCR_LONGEST_SIDE, _OCR_LONGEST_SIDE), Image.Resampling.LANCZOS)
    png = io.BytesIO()
    image.save(png, "PNG")
    keep = {k: v for k in ("SYSTEMROOT", "PATH", "TESSDATA_PREFIX") if (v := os.environ.get(k))}
    done = subprocess.run(  # noqa: S603 - fixed program found on PATH, fixed arguments
        [exe, "stdin", "stdout", "-l", "eng"],
        input=png.getvalue(),
        capture_output=True,
        timeout=OCR_SECONDS,
        env={**keep, "OMP_THREAD_LIMIT": "1"},  # one thread: the free server has one CPU
        check=True,
    )
    return done.stdout.decode("utf-8", "replace")


def _picture(data: bytes) -> Iterator[tuple[str, str]]:
    from PIL import Image, ImageOps

    from c2c_api.modules.files.checks import MAX_PIXELS

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    with Image.open(io.BytesIO(data)) as image:
        yield "", _recognise(ImageOps.exif_transpose(image))


def _pdf(data: bytes) -> Iterator[tuple[str, str]]:
    from pypdf import PdfReader

    scans = 0
    for n, page in enumerate(PdfReader(io.BytesIO(data)).pages, start=1):
        found = page.extract_text() or ""
        if len("".join(found.split())) < _SCAN_CHARS and scans < OCR_PAGES and shutil.which("tesseract"):
            scans += 1
            seen = _scanned_page(data, n - 1)
            found = seen if len(seen.split()) > len(found.split()) else found
        yield f"Page {n}", found


def _scanned_page(data: bytes, index: int) -> str:
    """Draws one PDF page as a picture (200 dots an inch) and reads its text."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    try:
        page = pdf[index]
        try:
            bitmap = page.render(scale=200 / 72, grayscale=True)
            return _recognise(bitmap.to_pil())
        finally:
            page.close()
    finally:
        pdf.close()


def _docx(data: bytes) -> Iterator[tuple[str, str]]:
    from docx import Document
    from docx.table import Table

    lines: list[str] = []
    for block in Document(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            lines += [" | ".join(c.text.strip() for c in row.cells) for row in block.rows]
        else:
            lines.append(block.text)
    yield "", "\n".join(lines)


def _xlsx(data: bytes) -> Iterator[tuple[str, str]]:
    from openpyxl import load_workbook

    # data_only: the results saved in the file, never the formulas.
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    for sheet in book.worksheets:
        lines: list[str] = []
        size = 0
        for row in sheet.iter_rows(values_only=True):
            cells = ["" if v is None else str(v) for v in row]
            if any(cells):
                lines.append(" | ".join(cells).rstrip(" |"))
                size += len(lines[-1])
                if size > MAX_CHARS:
                    break
        yield f"Sheet {sheet.title}"[:120], "\n".join(lines)


def _plain(data: bytes) -> Iterator[tuple[str, str]]:
    from c2c_api.modules.files.checks import decode_text

    yield "", decode_text(data)


_READERS = {
    "pdf": _pdf,
    "docx": _docx,
    "xlsx": _xlsx,
    "csv": _plain,
    "txt": _plain,
    "png": _picture,
    "jpg": _picture,
}


def _pieces(text: str) -> Iterator[str]:
    """Splits long text at line ends where possible."""
    while len(text) > PART_CHARS:
        at = text.rfind("\n", PART_CHARS // 2, PART_CHARS)
        at = at if at > 0 else PART_CHARS
        yield text[:at].strip()
        text = text[at:]
    yield text.strip()


def extract(kind: str, data: bytes) -> Extracted:
    parts: list[tuple[str, str]] = []
    total = 0
    for label, text in _READERS[kind](data):
        # PostgreSQL text cannot hold NUL; lone surrogates cannot be written as UTF-8.
        clean = text.replace("\0", "").encode("utf-8", "ignore").decode("utf-8")
        for piece in _pieces(clean):
            if not piece:
                continue
            if total + len(piece) > MAX_CHARS or len(parts) >= MAX_PARTS:
                return Extracted("ready", parts, cut=True)
            parts.append((label, piece))
            total += len(piece)
    return Extracted("ready" if parts else "empty", parts)


def _run(kind: str, data: bytes) -> Extracted:
    keep = {k: v for k in ("SYSTEMROOT", "PATH", "LANG", "TESSDATA_PREFIX") if (v := os.environ.get(k))}
    try:
        done = subprocess.run(  # noqa: S603 - fixed command; `kind` is one of KINDS
            [sys.executable, "-I", "-m", "c2c_api.modules.files.extract", kind],
            input=data,
            capture_output=True,
            timeout=OCR_SECONDS if kind in OCR_KINDS else SECONDS,
            env=keep,
            check=True,
        )
        out = json.loads(done.stdout)
        return Extracted(out["status"], [(a, b) for a, b in out["parts"]], out["cut"])
    except (subprocess.SubprocessError, OSError, ValueError, KeyError):
        return Extracted("failed", [])


async def read_text(kind: str, data: bytes) -> Extracted:
    """The file's text. A file that cannot be read gives status "failed", never an error."""
    async with _one_at_a_time:
        return await asyncio.to_thread(_run, kind, data)


def _limit_this_process() -> None:
    if sys.platform != "win32":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
        cpu = OCR_SECONDS if sys.argv[1:2] and sys.argv[1] in OCR_KINDS else SECONDS
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        try:  # if memory runs out, this process goes first, not the API
            with open("/proc/self/oom_score_adj", "w") as f:
                f.write("1000")
        except OSError:
            pass


if __name__ == "__main__":
    _limit_this_process()
    result = extract(sys.argv[1], sys.stdin.buffer.read())
    sys.stdout.write(json.dumps({"status": result.status, "parts": result.parts, "cut": result.cut}))
