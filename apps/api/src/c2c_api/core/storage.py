"""Private file storage (Supabase Storage), reached only by the API with the server's secret key.

The bucket is private and has no access rules for browsers, so a file can be read only through the
API, which checks the person's permission every time. There are no public or signed links.
"""

import httpx
import structlog

from c2c_api.core.config import get_settings
from c2c_api.core.errors import AppError

log = structlog.get_logger()
BUCKET = "company-files"


class StorageUnavailable(AppError):
    status_code = 503
    code = "storage_unavailable"


def configured() -> bool:
    return get_settings().supabase_secret_key is not None


def _client() -> httpx.AsyncClient:
    settings = get_settings()
    if settings.supabase_secret_key is None:
        raise StorageUnavailable("File storage is not set up on this server.")
    key = settings.supabase_secret_key.get_secret_value()
    return httpx.AsyncClient(
        base_url=f"{settings.supabase_url.rstrip('/')}/storage/v1",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=30,
    )


def _failed(action: str, detail: str) -> StorageUnavailable:
    log.error("storage_failed", action=action, detail=detail)  # never the file's name or contents
    return StorageUnavailable("File storage is not answering. Please try again.")


async def put(path: str, data: bytes) -> None:
    """Saves a new file. Creates the private bucket the first time."""
    async with _client() as http:
        try:
            for attempt in (1, 2):
                # Always stored as plain bytes, so storage itself would never show it as a page.
                r = await http.post(
                    f"/object/{BUCKET}/{path}", content=data, headers={"Content-Type": "application/octet-stream"}
                )
                if r.is_success:
                    return
                if attempt == 1 and "bucket not found" in r.text.lower():
                    made = await http.post("/bucket", json={"id": BUCKET, "name": BUCKET, "public": False})
                    if made.is_success or "already exists" in made.text.lower():
                        continue
                    raise _failed("bucket", str(made.status_code))
                break
        except httpx.HTTPError as exc:
            raise _failed("put", type(exc).__name__) from exc
    raise _failed("put", str(r.status_code))


async def get(path: str) -> bytes:
    async with _client() as http:
        try:
            r = await http.get(f"/object/authenticated/{BUCKET}/{path}")
        except httpx.HTTPError as exc:
            raise _failed("get", type(exc).__name__) from exc
    if not r.is_success:
        raise _failed("get", str(r.status_code))
    return r.content


async def remove(path: str) -> None:
    """Deletes a file. One that is already gone counts as deleted."""
    async with _client() as http:
        try:
            r = await http.request("DELETE", f"/object/{BUCKET}", json={"prefixes": [path]})
        except httpx.HTTPError as exc:
            raise _failed("remove", type(exc).__name__) from exc
    if not r.is_success and "not found" not in r.text.lower():
        raise _failed("remove", str(r.status_code))
