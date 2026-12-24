"""Virus scanning with ClamAV (its own program, reached over the private network).

``CLAMAV_HOST`` unset = no scanner: then only companies with made-up data may upload (see
modules/files). With a scanner every file is checked before it is saved, and if the scanner does
not answer the upload is refused: a file is never saved as if it had been checked.
"""

import asyncio
import struct

import structlog

from c2c_api.core.config import get_settings
from c2c_api.core.errors import AppError

log = structlog.get_logger()
_CHUNK = 64 * 1024


class ScannerUnavailable(AppError):
    status_code = 503
    code = "scanner_unavailable"


def configured() -> bool:
    return bool(get_settings().clamav_host)


async def _ask(host: str, port: int, data: bytes) -> str:
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(b"zINSTREAM\0")
        for i in range(0, len(data), _CHUNK):
            piece = data[i : i + _CHUNK]
            writer.write(struct.pack("!I", len(piece)) + piece)
            await writer.drain()
        writer.write(struct.pack("!I", 0))
        await writer.drain()
        return (await reader.read(4096)).decode("utf-8", "replace").strip("\0\r\n ")
    finally:
        writer.close()


async def is_clean(data: bytes) -> bool:
    """True = checked and clean, False = a virus was found. Anything else is an error."""
    settings = get_settings()
    try:
        async with asyncio.timeout(60):
            answer = await _ask(settings.clamav_host or "", settings.clamav_port, data)
    except (OSError, TimeoutError) as exc:
        log.error("virus_scan_failed", error=type(exc).__name__)
        raise ScannerUnavailable("The virus check is not answering, so the file was not saved.") from exc
    if answer.endswith(" FOUND"):
        log.warning("virus_found", signature=answer.removeprefix("stream: ").removesuffix(" FOUND"))
        return False
    if answer != "stream: OK":
        log.error("virus_scan_failed", error="unexpected answer")
        raise ScannerUnavailable("The virus check could not finish, so the file was not saved.")
    return True
