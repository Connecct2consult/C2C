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
import signal
import subprocess  # noqa: S404 - runs only this module
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

MAX_CHARS = 400_000  # per file, about 200 pages
MAX_PARTS = 600
PART_CHARS = 4_000
SECONDS = 30
# Text recognition is slow on the free server (about 10 seconds a page at 0.1 CPU), so the reading
# process gets longer, and a PDF has at most this many scanned pages read. No recognition starts
# after OCR_BUDGET seconds, and each one must end by then, well before the process is stopped at
# OCR_SECONDS. Pages not read keep their own text, and the file is marked cut.
OCR_SECONDS = 90
OCR_BUDGET = 60
OCR_PAGES = 10
_OCR_MIN_SECONDS = 5  # not worth starting a page with less time than this left
OCR_KINDS = ("pdf", "png", "jpg")
# A page with fewer letters than this is taken to be a scan (some scans carry a page number or a
# stamp as text). The page keeps whichever of the two readings has more words.
_SCAN_CHARS = 10
_OCR_LONGEST_SIDE = 4000
_SCAN_DPI = 200
MEMORY_BYTES = 512 * 1024 * 1024
# One at a time: the free server has little memory.
_one_at_a_time = asyncio.Semaphore(1)


@dataclass(frozen=True, slots=True)
class Extracted:
    status: str  # ready | empty | failed
    parts: list[tuple[str, str]]  # (where it was found, text)
    cut: bool = False  # the file has more text than is kept, or parts of it could not be read


@dataclass(slots=True)
class _Budget:
    """Time left for text recognition in this reading, and whether some of it was not read."""

    ends: float = field(default_factory=lambda: time.monotonic() + OCR_BUDGET)
    missed: bool = False

    def left(self) -> float:
        return self.ends - time.monotonic()


_budget = _Budget()


class NoTextReader(Exception):
    """Tesseract is not installed on this computer."""


class NoTimeLeft(Exception):
    """The time for text recognition in this file is used up."""


def _on_white(image: "Image.Image") -> "Image.Image":
    """A picture with see-through parts, put on white: black text on nothing would otherwise turn
    into black on black once the colours are dropped."""
    from PIL import Image

    if image.mode not in ("RGBA", "LA", "PA") and "transparency" not in image.info:
        return image
    if max(image.size) > _OCR_LONGEST_SIDE:  # smaller first: less memory for the copies below
        image.thumbnail((_OCR_LONGEST_SIDE, _OCR_LONGEST_SIDE), Image.Resampling.LANCZOS)
    image = image.convert("RGBA")
    white = Image.new("RGBA", image.size, "white")
    white.alpha_composite(image)
    return white


def _recognise(image: "Image.Image") -> str:
    """The text Tesseract finds in a picture, in English, within the time left."""
    from PIL import Image

    exe = shutil.which("tesseract")
    if not exe:
        raise NoTextReader
    seconds = _budget.left()
    if seconds < _OCR_MIN_SECONDS:
        raise NoTimeLeft
    image = _on_white(image).convert("L")
    if max(image.size) > _OCR_LONGEST_SIDE:
        image.thumbnail((_OCR_LONGEST_SIDE, _OCR_LONGEST_SIDE), Image.Resampling.LANCZOS)
    png = io.BytesIO()
    image.save(png, "PNG")
    keep = {k: v for k in ("SYSTEMROOT", "PATH", "TESSDATA_PREFIX") if (v := os.environ.get(k))}
    done = subprocess.run(  # noqa: S603 - fixed program found on PATH, fixed arguments
        [exe, "stdin", "stdout", "-l", "eng"],
        input=png.getvalue(),
        capture_output=True,
        timeout=seconds,  # stopped and waited for when it runs over (subprocess.run does both)
        env={**keep, "OMP_THREAD_LIMIT": "1"},  # one thread: the free server has one CPU
        check=True,
    )
    return done.stdout.decode("utf-8", "replace")


def _picture(data: bytes) -> Iterator[tuple[str, str]]:
    from PIL import Image, ImageOps

    from c2c_api.modules.files.checks import MAX_PIXELS

    Image.MAX_IMAGE_PIXELS = max(MAX_PIXELS.values())
    with Image.open(io.BytesIO(data)) as image:
        if image.width * image.height > MAX_PIXELS["jpg" if image.format == "JPEG" else "png"]:
            raise ValueError("picture too large")  # checked when added; this is a second guard
        # Made smaller before anything else, in place, so a large picture is never copied at full
        # size. A large JPEG is even unpacked straight at the smaller size, in grey.
        image.draft("L", (_OCR_LONGEST_SIDE, _OCR_LONGEST_SIDE))
        image.thumbnail((_OCR_LONGEST_SIDE, _OCR_LONGEST_SIDE), Image.Resampling.LANCZOS)
        ImageOps.exif_transpose(image, in_place=True)
        yield "", _recognise(image)


def _pdf(data: bytes) -> Iterator[tuple[str, str]]:
    from pypdf import PdfReader

    scans = 0
    reader = shutil.which("tesseract")
    for n, page in enumerate(PdfReader(io.BytesIO(data)).pages, start=1):
        found = page.extract_text() or ""
        if reader and len("".join(found.split())) < _SCAN_CHARS:
            if scans >= OCR_PAGES:
                _budget.missed = True
            else:
                scans += 1
                try:
                    seen = _scanned_page(data, n - 1)
                    found = seen if len(seen.split()) > len(found.split()) else found
                except Exception:  # noqa: BLE001 - one page that cannot be read must not lose the others
                    _budget.missed = True
        yield f"Page {n}", found


def _scanned_page(data: bytes, index: int) -> str:
    """Draws one PDF page as a picture (200 dots an inch, smaller for a very large page) and reads
    its text."""
    import pypdfium2 as pdfium

    if _budget.left() < _OCR_MIN_SECONDS:
        raise NoTimeLeft
    pdf = pdfium.PdfDocument(data)
    try:
        page = pdf[index]
        try:
            bitmap = page.render(scale=_scale(page.get_size()), grayscale=True)
            return _recognise(bitmap.to_pil())
        finally:
            page.close()
    finally:
        pdf.close()


def _scale(points: tuple[float, float]) -> float:
    """How much to enlarge a page (its size in points, 72 an inch) when drawing it: 200 dots an
    inch, but never more than _OCR_LONGEST_SIDE on its longest side."""
    longest = max(points[0], points[1], 1.0)
    return min(_SCAN_DPI / 72, _OCR_LONGEST_SIDE / longest)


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
    global _budget  # noqa: PLW0603 - one reading at a time in this process
    _budget = _Budget()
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
    return Extracted("ready" if parts else "empty", parts, cut=_budget.missed)


def _run(kind: str, data: bytes) -> Extracted:
    keep = {k: v for k in ("SYSTEMROOT", "PATH", "LANG", "TESSDATA_PREFIX") if (v := os.environ.get(k))}
    try:
        # Its own process group, so Tesseract, started by it, is stopped with it (_stop_all).
        proc = subprocess.Popen(  # noqa: S603 - fixed command; `kind` is one of KINDS
            [sys.executable, "-I", "-m", "c2c_api.modules.files.extract", kind],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=keep,
            start_new_session=sys.platform != "win32",
        )
    except OSError:
        return Extracted("failed", [])
    try:
        stdout, _ = proc.communicate(data, timeout=OCR_SECONDS if kind in OCR_KINDS else SECONDS)
        if proc.returncode != 0:
            return Extracted("failed", [])
        out = json.loads(stdout)
        return Extracted(out["status"], [(a, b) for a, b in out["parts"]], out["cut"])
    except (subprocess.SubprocessError, OSError, ValueError, KeyError):
        return Extracted("failed", [])
    finally:
        _stop_all(proc)


def _stop_all(proc: "subprocess.Popen[bytes]") -> None:
    """The reading process and anything it started are gone when this returns."""
    if sys.platform != "win32":
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # the whole group, Tesseract included
        except (ProcessLookupError, PermissionError):
            pass  # all of it has ended already
    proc.kill()
    proc.wait()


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
