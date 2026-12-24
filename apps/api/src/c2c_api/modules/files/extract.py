"""Reads the text out of a file, in a separate program with a time and memory limit.

Uploaded files are untrusted: a broken or hostile one may hang or crash the reader. So the reading
happens in its own short-lived process that gets the file on its input, none of the server's
settings or keys, and is stopped when it takes too long. The server only gets plain text back.

Run by ``read_text``; as a program: ``python -m c2c_api.modules.files.extract <kind>``.
"""

import asyncio
import json
import os
import subprocess  # noqa: S404 - runs only this module
import sys
from collections.abc import Iterator
from dataclasses import dataclass

MAX_CHARS = 400_000  # per file, about 200 pages
MAX_PARTS = 600
PART_CHARS = 4_000
SECONDS = 30
MEMORY_BYTES = 512 * 1024 * 1024
# One at a time: the free server has little memory.
_one_at_a_time = asyncio.Semaphore(1)


@dataclass(frozen=True, slots=True)
class Extracted:
    status: str  # ready | empty | failed
    parts: list[tuple[str, str]]  # (where it was found, text)
    cut: bool = False  # the file has more text than is kept


def _pdf(data: bytes) -> Iterator[tuple[str, str]]:
    import io

    from pypdf import PdfReader

    for n, page in enumerate(PdfReader(io.BytesIO(data)).pages, start=1):
        yield f"Page {n}", page.extract_text() or ""


def _docx(data: bytes) -> Iterator[tuple[str, str]]:
    import io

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
    import io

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


_READERS = {"pdf": _pdf, "docx": _docx, "xlsx": _xlsx, "csv": _plain, "txt": _plain}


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
    keep = {k: v for k in ("SYSTEMROOT", "PATH", "LANG") if (v := os.environ.get(k))}
    try:
        done = subprocess.run(  # noqa: S603 - fixed command; `kind` is one of KINDS
            [sys.executable, "-I", "-m", "c2c_api.modules.files.extract", kind],
            input=data,
            capture_output=True,
            timeout=SECONDS,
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
        resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))
        try:  # if memory runs out, this process goes first, not the API
            with open("/proc/self/oom_score_adj", "w") as f:
                f.write("1000")
        except OSError:
            pass


if __name__ == "__main__":
    _limit_this_process()
    result = extract(sys.argv[1], sys.stdin.buffer.read())
    sys.stdout.write(json.dumps({"status": result.status, "parts": result.parts, "cut": result.cut}))
