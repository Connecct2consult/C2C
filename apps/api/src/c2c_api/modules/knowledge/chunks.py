"""Cuts a file's text into pieces small enough to search and to quote (E7-3).

The text comes from ``files.extract`` as parts with where they were found (page 3, sheet "Costs").
Each part becomes one or more pieces of about ``SIZE`` characters. Pieces never cross a part, so
each keeps its page or sheet for citations, and neighbours overlap a little so a sentence cut at the
edge is still found whole in one of them. Cuts fall at a paragraph, line or sentence end if one is
near, otherwise at a space.
"""

from dataclasses import dataclass

SIZE = 1_500
OVERLAP = 200
_BREAKS = ("\n\n", "\n", ". ", "? ", "! ", "; ", " ")


@dataclass(frozen=True, slots=True)
class Chunk:
    label: str
    content: str


def _cut_at(text: str, start: int) -> int:
    end = start + SIZE
    if end >= len(text):
        return len(text)
    window = text[start + SIZE // 2 : end]
    for mark in _BREAKS:
        at = window.rfind(mark)
        if at != -1:
            return start + SIZE // 2 + at + len(mark)
    return end


def split(parts: list[tuple[str, str]]) -> list[Chunk]:
    out: list[Chunk] = []
    for label, content in parts:
        text = content.strip()
        start = 0
        while start < len(text):
            end = _cut_at(text, start)
            piece = text[start:end].strip()
            if piece:
                out.append(Chunk(label[:120], piece))
            if end >= len(text):
                break
            # Start the next piece a little earlier, at a word start, so the edge is covered twice.
            back = max(end - OVERLAP, start + 1)
            space = text.find(" ", back, end)
            start = space + 1 if space != -1 else end
    return out
