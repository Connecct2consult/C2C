"""Virus scanning of uploaded files. Two scanners, one answer:

* ClamAV (``CLAMAV_HOST``): our own program, reached over the private network. It comes first, and it
  is the only one that opens uploads for real clients (modules/files).
* Cloudmersive (``CLOUDMERSIVE_API_KEY``, D-36): an outside service on its free evaluation plan. The
  file's bytes are sent to them (never its name or whose it is), so only companies with made-up data
  use it. Free plan: files up to 3.5 MB, 600 scans a month, one at a time, one a second.

With neither, files of companies with made-up data are saved and marked "not scanned". With one,
every file is checked before it is saved, and anything but a clear "clean" refuses it: no answer, a
timeout, a used-up allowance, a wrong key. A file is never saved as if it had been checked.
"""

import asyncio
import struct

import httpx
import structlog

from c2c_api.core.config import get_settings
from c2c_api.core.errors import AppError

log = structlog.get_logger()
_CHUNK = 64 * 1024
_TIMEOUT = 60  # seconds in all, waiting for our turn included
CLOUDMERSIVE_URL = "https://api.cloudmersive.com/virus/scan/file"
CLOUDMERSIVE_MAX_BYTES = 33 * 1024 * 1024 // 10  # 3.3 MB as shown to people; the plan's limit is 3.5 MB
_GAP = 1.1  # seconds between two scans: the free plan takes one a second
_one_at_a_time = asyncio.Lock()


class ScannerUnavailable(AppError):
    status_code = 503
    code = "scanner_unavailable"


def own_scanner() -> bool:
    """Our own scanner runs: files stay with us, so real clients may add them."""
    return bool(get_settings().clamav_host)


def _outside_key() -> str:
    key = get_settings().cloudmersive_api_key
    return key.get_secret_value().strip() if key else ""


def configured() -> bool:
    """Files are checked before they are saved."""
    return own_scanner() or bool(_outside_key())


def max_bytes() -> int | None:
    """The largest file the scanner in use takes, when that is less than our own limit."""
    return CLOUDMERSIVE_MAX_BYTES if _outside_key() and not own_scanner() else None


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
    return await (_clamav(data) if own_scanner() else _cloudmersive(data))


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=_TIMEOUT)


async def _cloudmersive(data: bytes) -> bool:
    failed = ScannerUnavailable("The virus check could not finish, so the file was not saved.")
    try:
        async with asyncio.timeout(_TIMEOUT), _one_at_a_time:
            try:
                async with _client() as http:
                    r = await http.post(
                        CLOUDMERSIVE_URL,
                        headers={"Apikey": _outside_key()},
                        files={"inputFile": ("file", data, "application/octet-stream")},
                    )
            finally:
                await asyncio.sleep(_GAP)
    except (httpx.HTTPError, TimeoutError) as exc:
        log.error("virus_scan_failed", scanner="cloudmersive", error=type(exc).__name__)
        raise ScannerUnavailable("The virus check is not answering, so the file was not saved.") from exc
    if r.status_code != 200:  # wrong key, allowance used up, too many at once...: never their text, only the number
        log.error("virus_scan_failed", scanner="cloudmersive", status=r.status_code)
        raise failed
    try:
        answer = r.json()
    except ValueError as exc:
        log.error("virus_scan_failed", scanner="cloudmersive", error="unreadable answer")
        raise failed from exc
    clean = answer.get("CleanResult") if isinstance(answer, dict) else None
    if clean is False or (clean is True and answer.get("FoundViruses")):
        log.warning("virus_found", scanner="cloudmersive")
        return False
    if clean is not True:
        log.error("virus_scan_failed", scanner="cloudmersive", error="unexpected answer")
        raise failed
    return True


async def _clamav(data: bytes) -> bool:
    settings = get_settings()
    try:
        async with asyncio.timeout(_TIMEOUT):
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
