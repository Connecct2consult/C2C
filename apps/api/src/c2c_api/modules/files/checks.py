"""What an uploaded file must look like before anything else touches it: an allowed type whose
contents really are that type, and a harmless name. Nothing here opens or runs the file."""

import io
import re
import unicodedata
import zipfile

from c2c_api.core.errors import AppError

# Kept under the web server's 10 MB request limit and small enough for the free server's memory.
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_UNPACKED_BYTES = 60 * 1024 * 1024
MAX_ZIP_ENTRIES = 3000
KINDS = ("pdf", "docx", "xlsx", "csv", "txt", "png", "jpg")
# Name endings that are another name for a kind.
_ALIASES = {"jpeg": "jpg"}
# Pictures are read by text recognition (E7-7) next to the API in 512 MB. A PNG must be unpacked at
# full size (4 bytes a pixel); a JPEG is unpacked straight at the reading size, so it may be larger.
# Measured 2026-12-26 at 0.1 CPU: a see-through 25 MP PNG peaks at about 345 MB, a 40 MP JPEG at 236.
MAX_PIXELS = {"png": 20_000_000, "jpg": 40_000_000}
MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
    "png": "image/png",
    "jpg": "image/jpeg",
}
_IMAGE_START = {"png": b"\x89PNG\r\n\x1a\n", "jpg": b"\xff\xd8\xff"}
_OFFICE_MAIN = {"docx": "word/document.xml", "xlsx": "xl/workbook.xml"}


class FileRefused(AppError):
    status_code = 422
    code = "file_refused"


def clean_name(raw: str) -> str:
    """The file's own name without folders, control characters or tricks that hide its ending."""
    name = unicodedata.normalize("NFC", raw).replace("\\", "/").rsplit("/", 1)[-1]
    # Cc/Cf: control and invisible characters, including the ones that write text backwards.
    name = "".join(c for c in name if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Zl", "Zp"))
    name = re.sub(r"\s+", " ", re.sub(r'[<>:"|?*]', "_", name)).strip(" .")
    if not name or len(name) > 150:
        raise FileRefused("The file name must have 1 to 150 characters.", code="file_name")
    return name


def clean_folder(raw: str) -> str:
    folder = "".join(c for c in unicodedata.normalize("NFC", raw) if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))
    folder = re.sub(r"\s+", " ", folder).strip()
    if len(folder) > 80:
        raise FileRefused("The folder name can have at most 80 characters.", code="folder_name")
    return folder


def decode_text(data: bytes) -> str:
    """Text as UTF-8, or the older Windows encoding Excel still uses for CSV."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def check(name: str, data: bytes) -> str:
    """The file's kind, or FileRefused. The name's ending and the contents must agree."""
    kind = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    kind = _ALIASES.get(kind, kind)
    if kind not in KINDS:
        raise FileRefused(
            "Only PDF, Word (.docx), Excel (.xlsx), CSV, text and picture (.png, .jpg) files can be added.",
            code="file_type",
        )
    if not data:
        raise FileRefused("The file is empty.", code="file_empty")
    wrong = FileRefused(f"This is not a working .{kind} file.", code="file_contents")
    if kind == "pdf":
        if b"%PDF-" not in data[:1024]:
            raise wrong
    elif kind in _IMAGE_START:
        if not data.startswith(_IMAGE_START[kind]):
            raise wrong
        _check_picture(kind, data, wrong)
    elif kind in _OFFICE_MAIN:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                entries = z.infolist()
        except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError) as exc:
            raise wrong from exc
        names = {e.filename.lower() for e in entries}
        if "[content_types].xml" not in names or _OFFICE_MAIN[kind] not in names:
            raise wrong
        if any(n.endswith("vbaproject.bin") for n in names):
            raise FileRefused("Files with macros cannot be added.", code="file_macros")
        if len(entries) > MAX_ZIP_ENTRIES or sum(e.file_size for e in entries) > MAX_UNPACKED_BYTES:
            raise FileRefused("This file is too large once it is opened.", code="file_too_large")
    else:
        try:
            text = decode_text(data)
        except UnicodeDecodeError as exc:
            raise wrong from exc
        if "\0" in text:
            raise wrong
    return kind


def _check_picture(kind: str, data: bytes, wrong: FileRefused) -> None:
    """Reads only the picture's header (its size and type), never its pixels."""
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data), formats=["PNG" if kind == "png" else "JPEG"]) as image:
            width, height = image.size
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise wrong from exc
    if width * height > MAX_PIXELS[kind]:
        limit = MAX_PIXELS[kind] // 1_000_000
        raise FileRefused(f"This picture is too large: at most {limit} million pixels.", code="file_too_large")
