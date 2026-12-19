"""Downloads of an AI answer as PDF, Word or Excel (backlog E6-6, deliverable export).

The answer is Markdown written by the AI team. It is read into simple blocks (headings,
paragraphs, lists, tables) and written out by free, open-source libraries: fpdf2 (PDF),
python-docx (Word) and openpyxl (Excel). Nothing is sent anywhere; files are built in memory.

Excel: every table of the answer gets its own sheet, with figures such as ``60,000``, ``(2,000)``
or ``41.7%`` stored as numbers so they can be calculated with. Text is always stored as text, so
a cell starting with ``=`` can never become a formula. A first sheet holds the whole answer.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

from markdown_it import MarkdownIt

Format = Literal["pdf", "docx", "xlsx"]
MEDIA_TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
DISCLAIMER = "Written by AI. Check figures and conclusions before relying on them."
PREPARED = "Prepared by the Connect2Consult AI team"

# Fonts for PDF that can show any language: the server image installs DejaVu (Dockerfile); a
# Windows computer has Arial. Without either, PDF falls back to a basic font (Latin letters only).
FONTS = (
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
)


@dataclass(frozen=True, slots=True)
class Heading:
    level: int
    text: str


@dataclass(frozen=True, slots=True)
class Paragraph:
    text: str


@dataclass(frozen=True, slots=True)
class Items:
    ordered: bool
    items: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Table:
    rows: tuple[tuple[str, ...], ...]  # the first row is the header


Block = Heading | Paragraph | Items | Table


@dataclass(slots=True)
class Document:
    title: str
    asked_on: datetime
    blocks: list[Block] = field(default_factory=list)


# ---------- reading the answer ----------
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def plain(text: str) -> str:
    """Markdown inline text without its marks (bold, code, links keep their words)."""
    text = _LINK.sub(r"\1", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def parse(markdown: str) -> list[Block]:
    tokens = MarkdownIt("commonmark").enable("table").parse(markdown)
    blocks: list[Block] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == "heading_open":
            blocks.append(Heading(int(tok.tag[1]), tokens[i + 1].content.strip()))
            i += 3
        elif tok.type == "paragraph_open":
            blocks.append(Paragraph(tokens[i + 1].content.strip()))
            i += 3
        elif tok.type in ("bullet_list_open", "ordered_list_open"):
            ordered, depth, items = tok.type == "ordered_list_open", 0, []
            while i < len(tokens):
                t = tokens[i]
                if t.type in ("bullet_list_open", "ordered_list_open"):
                    depth += 1
                elif t.type in ("bullet_list_close", "ordered_list_close"):
                    depth -= 1
                    if depth == 0:
                        break
                elif t.type == "inline" and t.content.strip():
                    items.append(t.content.strip())
                i += 1
            blocks.append(Items(ordered, tuple(items)))
            i += 1
        elif tok.type == "table_open":
            rows: list[tuple[str, ...]] = []
            row: list[str] = []
            while tokens[i].type != "table_close":
                t = tokens[i]
                if t.type == "tr_open":
                    row = []
                elif t.type == "inline":
                    row.append(plain(t.content))
                elif t.type == "tr_close":
                    rows.append(tuple(row))
                i += 1
            if rows:
                blocks.append(Table(tuple(rows)))
            i += 1
        elif tok.type in ("fence", "code_block"):
            blocks.append(Paragraph(tok.content.strip()))
            i += 1
        else:
            i += 1
    return blocks


def document(title: str, asked_on: datetime, answer: str) -> Document:
    return Document(title=title, asked_on=asked_on, blocks=parse(answer))


def _subtitle(doc: Document) -> str:
    return f"Asked on {doc.asked_on:%d %b %Y}. {PREPARED}."


# ---------- numbers for Excel ----------
_NUMBER = re.compile(r"^\(?-?[A-Za-z$£€]{0,4}\s?-?\d[\d,]*(\.\d+)?\)?$")


def number(text: str) -> tuple[float, bool] | None:
    """A figure as a number, and whether it is a percentage; None when it is text.
    Accepts 60,000 / -2,000 / (2,000) / 41.7% / PKR 50,000 / $1,200.50."""
    s = text.strip().replace("\u2212", "-")
    percent = s.endswith("%")
    if percent:
        s = s[:-1].strip()
    if not s or not _NUMBER.match(s):
        return None
    negative = s.startswith("(") and s.endswith(")") or "-" in s
    digits = re.sub(r"[^\d.]", "", s)
    if not digits or digits.count(".") > 1:
        return None
    value = float(digits) * (-1 if negative else 1)
    return (value / 100, True) if percent else (value, False)


# ---------- writers ----------
def to_docx(doc: Document) -> bytes:
    from docx import Document as Docx
    from docx.shared import Pt

    out = Docx()
    out.add_heading(doc.title, level=0)
    out.add_paragraph(_subtitle(doc))

    def runs(paragraph, text: str) -> None:  # type: ignore[no-untyped-def]
        for n, part in enumerate(re.split(r"\*\*", _LINK.sub(r"\1", text).replace("`", ""))):
            if part:
                paragraph.add_run(part).bold = n % 2 == 1

    for b in doc.blocks:
        if isinstance(b, Heading):
            out.add_heading(plain(b.text), level=min(b.level, 4))
        elif isinstance(b, Paragraph):
            runs(out.add_paragraph(), b.text)
        elif isinstance(b, Items):
            for item in b.items:
                runs(out.add_paragraph(style="List Number" if b.ordered else "List Bullet"), item)
        elif isinstance(b, Table):
            width = max(len(r) for r in b.rows)
            table = out.add_table(rows=0, cols=width)
            table.style = "Table Grid"
            for r, row in enumerate(b.rows):
                cells = table.add_row().cells
                for c in range(width):
                    cells[c].text = row[c] if c < len(row) else ""
                    if r == 0:
                        for p in cells[c].paragraphs:
                            for run in p.runs:
                                run.bold = True
            out.add_paragraph()
    note = out.add_paragraph()
    note.add_run(DISCLAIMER).italic = True
    note.runs[0].font.size = Pt(9)
    buf = io.BytesIO()
    out.save(buf)
    return buf.getvalue()


def to_xlsx(doc: Document) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    wb = Workbook()
    for default in list(wb.worksheets):
        wb.remove(default)
    sheet = wb.create_sheet("Answer")
    sheet.column_dimensions["A"].width = 100

    def text_cell(ws, row: int, col: int, value: str, bold: bool = False):  # type: ignore[no-untyped-def]
        cell = ws.cell(row=row, column=col)
        cell.value = value
        cell.data_type = "s"  # always text: never a formula, whatever it starts with
        if bold:
            cell.font = Font(bold=True)
        return cell

    lines: list[tuple[str, bool]] = [(doc.title, True), (_subtitle(doc), False), ("", False)]
    tables: list[Table] = []
    for b in doc.blocks:
        if isinstance(b, Heading):
            lines.append((plain(b.text), True))
        elif isinstance(b, Paragraph):
            lines.append((plain(b.text), False))
        elif isinstance(b, Items):
            lines += [(("- " if not b.ordered else f"{n}. ") + plain(t), False) for n, t in enumerate(b.items, 1)]
        elif isinstance(b, Table):
            tables.append(b)
            lines.append((f"(Table {len(tables)}: see the sheet 'Table {len(tables)}')", False))
    lines += [("", False), (DISCLAIMER, False)]
    for r, (value, bold) in enumerate(lines, start=1):
        text_cell(sheet, r, 1, value, bold).alignment = Alignment(wrap_text=True, vertical="top")

    for n, t in enumerate(tables, start=1):
        ws = wb.create_sheet(f"Table {n}")
        for r, row in enumerate(t.rows, start=1):
            for c, value in enumerate(row, start=1):
                parsed = number(value) if r > 1 else None
                if parsed is None:
                    text_cell(ws, r, c, value, bold=r == 1)
                else:
                    cell = ws.cell(row=r, column=c, value=parsed[0])
                    cell.number_format = "0.0%" if parsed[1] else "#,##0.##"
        for c in range(1, max(len(r) for r in t.rows) + 1):
            ws.column_dimensions[ws.cell(row=1, column=c).column_letter].width = 22
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(doc: Document) -> bytes:
    from fpdf import FPDF
    from fpdf.fonts import FontFace

    pdf = FPDF(format="A4")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(auto=True, margin=18)
    font = next(((r, b) for r, b in FONTS if Path(r).is_file() and Path(b).is_file()), None)
    if font:
        pdf.add_font("Body", "", font[0])
        pdf.add_font("Body", "B", font[1])
        family = "Body"

        def safe(text: str) -> str:
            return text
    else:
        family = "helvetica"

        def safe(text: str) -> str:
            return text.encode("latin-1", "replace").decode("latin-1")

    pdf.set_title(safe(doc.title))
    pdf.set_creator("Connect2Consult")
    pdf.add_page()
    width = pdf.epw

    def write(text: str, size: float = 10.5, style: str = "", gap: float = 2, markdown: bool = True) -> None:
        pdf.set_font(family, style, size)
        pdf.multi_cell(width, size * 0.5, safe(text), markdown=markdown, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(gap)

    write(doc.title, 18, "B", 1, markdown=False)
    write(_subtitle(doc), 9, gap=5, markdown=False)
    for b in doc.blocks:
        if isinstance(b, Heading):
            write(plain(b.text), {1: 15, 2: 13.5, 3: 12}.get(b.level, 11), "B", 1.5, markdown=False)
        elif isinstance(b, Paragraph):
            write(_LINK.sub(r"\1", b.text).replace("`", ""))
        elif isinstance(b, Items):
            for n, item in enumerate(b.items, 1):
                bullet = f"{n}." if b.ordered else "\u2022" if font else "-"
                write(f"{bullet} {_LINK.sub(r'\1', item).replace('`', '')}", gap=0.5)
            pdf.ln(1.5)
        elif isinstance(b, Table):
            pdf.set_font(family, "", 9.5)
            cols = max(len(r) for r in b.rows)
            with pdf.table(
                headings_style=FontFace(emphasis="BOLD"), line_height=5.5, text_align="LEFT", width=width
            ) as table:
                for row in b.rows:
                    cells = table.row()
                    for c in range(cols):
                        cells.cell(safe(row[c] if c < len(row) else ""))
            pdf.ln(3)
    pdf.ln(2)
    write(DISCLAIMER, 8.5, markdown=False)
    return bytes(pdf.output())


def render(doc: Document, fmt: Format) -> bytes:
    return {"pdf": to_pdf, "docx": to_docx, "xlsx": to_xlsx}[fmt](doc)


def filename(title: str, asked_on: datetime, fmt: Format) -> str:
    """A safe file name: c2c-<words of the title>-<date>.<format>."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50].rstrip("-") or "answer"
    return f"c2c-{slug}-{asked_on:%Y-%m-%d}.{fmt}"
