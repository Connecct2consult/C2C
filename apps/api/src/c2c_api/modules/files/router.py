"""Company files (Phase 7, backlog E7-1 and E7-2; tables in migration 0030).

  GET    /v1/orgs/{org}/files                list, folders and what may be uploaded (knowledge.read)
  POST   /v1/orgs/{org}/files                the file as the request body (knowledge.manage)
  GET    /v1/orgs/{org}/files/{id}           one file with the text read from it
  GET    /v1/orgs/{org}/files/{id}/content   the file itself, always as a download
  PATCH  /v1/orgs/{org}/files/{id}           move to a folder, restrict (knowledge.manage)
  PUT    /v1/orgs/{org}/files/{id}/content   a new version of the file, same name (knowledge.manage)
  DELETE /v1/orgs/{org}/files/{id}           the file, its text and the stored copy (knowledge.manage)

Who may upload: with our own virus scanner (CLAMAV_HOST) every company, each file checked first.
Without it only companies with made-up data (c2c.ai_test_organizations): their files are checked by
the outside scanner when its key is set (core/virus_scan.py), else marked "not scanned". A real
client's upload is refused until our own scanner is running.

A file's text is also cut into pieces for search (modules/knowledge, E7-3): saved, replaced and
deleted in the same transaction as the file. Only the newest version's content is kept; earlier
versions are listed with who added them and when.

Audit entries carry ids only, never a file's name.
"""

import hashlib
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal
from urllib.parse import quote, unquote

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from c2c_api.core import audit, storage, virus_scan
from c2c_api.core.db import set_org_context, set_user_context
from c2c_api.core.deps import OrgContext, require
from c2c_api.core.errors import Conflict, Forbidden, NotFound
from c2c_api.core.ratelimit import FILE_UPLOAD, rate_limit
from c2c_api.modules.billing.features import require_feature
from c2c_api.modules.files import checks, extract
from c2c_api.modules.knowledge import index

log = structlog.get_logger()
router = APIRouter(prefix="/v1/orgs/{org_id}/files", tags=["files"])
READ = Depends(require("knowledge.read"))
MANAGE = Depends(require("knowledge.manage"))

# Free storage is 1 GB for everyone together.
MAX_COMPANY_BYTES = 100 * 1024 * 1024
MAX_COMPANY_FILES = 500
PREVIEW_CHARS = 20_000

UploadState = Literal["open", "no_scanner", "not_set_up"]
_COLUMNS = (
    "d.id, d.name, d.folder, d.kind, d.size_bytes, d.restricted, d.scan_status, d.text_status, d.text_cut, "
    "d.version, d.created_at, coalesce(u.display_name, u.email) AS added_by"
)
_FROM = "FROM c2c.knowledge_documents d LEFT JOIN c2c.users u ON u.id = d.created_by"


class FileOut(BaseModel):
    id: uuid.UUID
    name: str
    folder: str
    kind: Literal["pdf", "docx", "xlsx", "csv", "txt", "png", "jpg"]
    size_bytes: int
    restricted: bool
    scan_status: Literal["clean", "not_scanned"]
    text_status: Literal["ready", "empty", "failed"]
    text_cut: bool
    version: int
    created_at: datetime
    added_by: str | None


class FileVersion(BaseModel):
    version: int
    size_bytes: int
    created_at: datetime
    added_by: str | None


class FilePart(BaseModel):
    label: str
    content: str


class FileDetail(FileOut):
    max_file_bytes: int  # for a new version
    parts: list[FilePart]
    more_text: bool
    versions: list[FileVersion]


class Uploads(BaseModel):
    state: UploadState
    max_file_bytes: int
    used_bytes: int
    limit_bytes: int


class FilePage(BaseModel):
    items: list[FileOut]
    total: int
    folders: list[str]
    uploads: Uploads


class FilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    folder: Annotated[str, Field(max_length=200)] | None = None
    restricted: bool | None = None


async def _upload_state(ctx: OrgContext) -> UploadState:
    if not storage.configured():
        return "not_set_up"
    if virus_scan.own_scanner():
        return "open"
    made_up = await ctx.session.execute(
        text("SELECT EXISTS (SELECT 1 FROM c2c.ai_test_organizations WHERE org_id = :o)"), {"o": ctx.org_id}
    )
    return "open" if made_up.scalar() else "no_scanner"


async def _get(ctx: OrgContext, file_id: uuid.UUID) -> dict[str, Any]:
    row = (
        (
            await ctx.session.execute(
                text(f"SELECT {_COLUMNS}, d.storage_path {_FROM} WHERE d.id = :id AND d.org_id = :o"),  # noqa: S608
                {"id": file_id, "o": ctx.org_id},
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise NotFound("File not found")
    return dict(row)


async def _audit(ctx: OrgContext, action: str, file_id: uuid.UUID | None, **metadata: Any) -> None:
    await audit.record(
        ctx.actor, f"files.{action}", org_id=ctx.org_id, target_type="file", target_id=file_id, metadata=metadata
    )


def _max_bytes() -> int:
    return min(checks.MAX_FILE_BYTES, virus_scan.max_bytes() or checks.MAX_FILE_BYTES)


async def _read_body(request: Request) -> bytes:
    """The request body, stopping as soon as it is too large instead of reading it all first."""
    data, limit = bytearray(), _max_bytes()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise checks.FileRefused(f"The file is larger than {limit / 1024 / 1024:g} MB.", code="file_too_large")
    return bytes(data)


async def _receive(ctx: OrgContext, request: Request, name: str) -> tuple[bytes, str, bool, extract.Extracted]:
    """Receives, checks, scans and reads a file, then starts a new transaction as the same person.
    Refuses (and records) a file with a virus."""
    # Receiving, scanning and reading take seconds: give the database connection back meanwhile.
    await ctx.session.commit()
    data = await _read_body(request)
    kind = checks.check(name, data)
    scanned = virus_scan.configured()
    clean = await virus_scan.is_clean(data) if scanned else True
    found = await extract.read_text(kind, data) if clean else None

    # A new transaction: say again who is asking. Row Level Security checks their rights as of now.
    s = ctx.session
    await set_user_context(s, ctx.actor.user.id)
    await set_org_context(s, ctx.org_id)
    if found is None:
        await _audit(ctx, "blocked", None, reason="virus")
        await s.commit()
        raise checks.FileRefused("A virus was found in this file, so it was not saved.", code="file_infected")
    # One upload per company at a time from here, so two together cannot pass the limit.
    await s.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"files:{ctx.org_id}"})
    return data, kind, scanned, found


async def _save_text(ctx: OrgContext, file_id: uuid.UUID, found: extract.Extracted) -> None:
    """The text read from the file and its search pieces, replacing any earlier ones."""
    s = ctx.session
    await s.execute(
        text("DELETE FROM c2c.knowledge_document_parts WHERE document_id = :id AND org_id = :o"),
        {"id": file_id, "o": ctx.org_id},
    )
    if found.parts:
        await s.execute(
            text(
                "INSERT INTO c2c.knowledge_document_parts (document_id, org_id, position, label, content)"
                " VALUES (:id, :o, :n, :label, :content)"
            ),
            [
                {"id": file_id, "o": ctx.org_id, "n": n, "label": label, "content": content}
                for n, (label, content) in enumerate(found.parts)
            ],
        )
    await index.store(s, ctx.org_id, file_id, found.parts)


async def _add_version(ctx: OrgContext, file_id: uuid.UUID, version: int, data: bytes) -> None:
    await ctx.session.execute(
        text(
            "INSERT INTO c2c.knowledge_document_versions (document_id, org_id, version, size_bytes, sha256,"
            " created_by) VALUES (:id, :o, :v, :size, :sha, :by)"
        ),
        {
            "id": file_id,
            "o": ctx.org_id,
            "v": version,
            "size": len(data),
            "sha": hashlib.sha256(data).hexdigest(),
            "by": ctx.actor.user.id,
        },
    )


async def _commit_with(ctx: OrgContext, path: str, data: bytes) -> None:
    """Stores the file, then saves: never keeps a stored file nobody can see."""
    await storage.put(path, data)
    try:
        await ctx.session.commit()
    except BaseException:
        await storage.remove(path)
        raise


@router.get("", response_model=FilePage)
async def list_files(
    q: Annotated[str | None, Query(max_length=100, description="Part of a file name")] = None,
    folder: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    ctx: OrgContext = READ,
) -> FilePage:
    where = "WHERE d.org_id = :o"
    args: dict[str, Any] = {"o": ctx.org_id}
    if folder is not None:
        where += " AND d.folder = :folder"
        args["folder"] = folder
    if q and q.strip():
        where += " AND strpos(lower(d.name), lower(:q)) > 0"
        args["q"] = q.strip()
    s = ctx.session
    rows = (
        await s.execute(
            text(f"SELECT {_COLUMNS} {_FROM} {where} ORDER BY d.created_at DESC, d.id LIMIT :limit OFFSET :offset"),  # noqa: S608
            {**args, "limit": limit, "offset": offset},
        )
    ).mappings()
    items = [FileOut(**r) for r in rows]
    total = (await s.execute(text(f"SELECT count(*) {_FROM} {where}"), args)).scalar_one()  # noqa: S608
    folders = (
        await s.execute(
            text("SELECT DISTINCT folder FROM c2c.knowledge_documents WHERE org_id = :o AND folder <> '' ORDER BY 1"),
            {"o": ctx.org_id},
        )
    ).scalars()
    return FilePage(
        items=items,
        total=total,
        folders=list(folders),
        uploads=Uploads(
            state=await _upload_state(ctx),
            max_file_bytes=_max_bytes(),
            used_bytes=(await _usage(ctx))[0],
            limit_bytes=MAX_COMPANY_BYTES,
        ),
    )


async def _usage(ctx: OrgContext) -> tuple[int, int]:
    row = await ctx.session.execute(
        text("SELECT coalesce(sum(size_bytes), 0)::bigint, count(*) FROM c2c.knowledge_documents WHERE org_id = :o"),
        {"o": ctx.org_id},
    )
    used, count = row.one()
    return int(used), int(count)


@router.post(
    "",
    response_model=FileOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(FILE_UPLOAD))],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def add_file(
    request: Request,
    x_file_name: Annotated[str, Header(max_length=1000, description="File name, percent-encoded UTF-8")],
    x_file_folder: Annotated[str, Header(max_length=1000, description="Folder, percent-encoded UTF-8")] = "",
    x_file_restricted: Annotated[bool, Header(description="Only people who manage files may see it")] = False,
    *,
    background: BackgroundTasks,
    ctx: OrgContext = MANAGE,
) -> FileOut:
    await require_feature(ctx, "files")
    state = await _upload_state(ctx)
    if state == "not_set_up":
        raise storage.StorageUnavailable("File storage is not set up on this server.")
    if state == "no_scanner":
        raise Forbidden("Files can be added once virus scanning is running.", code="uploads_closed")
    name = checks.clean_name(unquote(x_file_name))
    folder = checks.clean_folder(unquote(x_file_folder))
    data, kind, scanned, found = await _receive(ctx, request, name)
    s = ctx.session
    used, count = await _usage(ctx)
    if used + len(data) > MAX_COMPANY_BYTES or count >= MAX_COMPANY_FILES:
        raise Conflict("Your company's file space is full. Delete files you no longer need.", code="files_full")
    file_id = uuid.uuid4()
    path = f"{ctx.org_id}/{file_id}"
    try:
        await s.execute(
            text(
                "INSERT INTO c2c.knowledge_documents (id, org_id, name, folder, kind, size_bytes, sha256, storage_path,"
                " restricted, scan_status, text_status, text_cut, created_by) VALUES (:id, :o, :name, :folder, :kind,"
                " :size, :sha, :path, :restricted, :scan, :text, :cut, :by)"
            ),
            {
                "id": file_id,
                "o": ctx.org_id,
                "name": name,
                "folder": folder,
                "kind": kind,
                "size": len(data),
                "sha": hashlib.sha256(data).hexdigest(),
                "path": path,
                "restricted": x_file_restricted,
                "scan": "clean" if scanned else "not_scanned",
                "text": found.status,
                "cut": found.cut,
                "by": ctx.actor.user.id,
            },
        )
    except IntegrityError as exc:
        raise Conflict("There is already a file with this name in this folder.", code="file_exists") from exc
    await _save_text(ctx, file_id, found)
    await _add_version(ctx, file_id, 1, data)
    await _audit(ctx, "added", file_id, kind=kind, size=len(data), scanned=scanned)
    out = FileOut(**{k: v for k, v in (await _get(ctx, file_id)).items() if k != "storage_path"})
    await _commit_with(ctx, path, data)
    background.add_task(index.fill_later, ctx.actor.user.id, ctx.org_id)
    return out


@router.put(
    "/{file_id}/content",
    response_model=FileOut,
    dependencies=[Depends(rate_limit(FILE_UPLOAD))],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def replace_file(
    file_id: uuid.UUID, request: Request, background: BackgroundTasks, ctx: OrgContext = MANAGE
) -> FileOut:
    """A new version: same name, folder and access; new content, text and search pieces. The old
    stored copy is removed once the new one is saved."""
    await require_feature(ctx, "files")
    state = await _upload_state(ctx)
    if state == "not_set_up":
        raise storage.StorageUnavailable("File storage is not set up on this server.")
    if state == "no_scanner":
        raise Forbidden("Files can be added once virus scanning is running.", code="uploads_closed")
    name = (await _get(ctx, file_id))["name"]
    data, kind, scanned, found = await _receive(ctx, request, name)
    row = await _get(ctx, file_id)  # again: it may have been deleted meanwhile
    used, _ = await _usage(ctx)
    if used - row["size_bytes"] + len(data) > MAX_COMPANY_BYTES:
        raise Conflict("Your company's file space is full. Delete files you no longer need.", code="files_full")
    version = row["version"] + 1
    path = f"{ctx.org_id}/{file_id}/v{version}"
    await ctx.session.execute(
        text(
            "UPDATE c2c.knowledge_documents SET version = :v, size_bytes = :size, sha256 = :sha,"
            " storage_path = :path, scan_status = :scan, text_status = :text, text_cut = :cut"
            " WHERE id = :id AND org_id = :o"
        ),
        {
            "v": version,
            "size": len(data),
            "sha": hashlib.sha256(data).hexdigest(),
            "path": path,
            "scan": "clean" if scanned else "not_scanned",
            "text": found.status,
            "cut": found.cut,
            "id": file_id,
            "o": ctx.org_id,
        },
    )
    await _save_text(ctx, file_id, found)
    await _add_version(ctx, file_id, version, data)
    await _audit(ctx, "replaced", file_id, kind=kind, size=len(data), scanned=scanned, version=version)
    out = FileOut(**{k: v for k, v in (await _get(ctx, file_id)).items() if k != "storage_path"})
    await _commit_with(ctx, path, data)
    try:
        await storage.remove(row["storage_path"])
    except storage.StorageUnavailable:
        log.warning("files.old_version_left", file_id=str(file_id))  # costs space only; never shown
    background.add_task(index.fill_later, ctx.actor.user.id, ctx.org_id)
    return out


@router.get("/{file_id}", response_model=FileDetail)
async def get_file(file_id: uuid.UUID, ctx: OrgContext = READ) -> FileDetail:
    row = await _get(ctx, file_id)
    parts: list[FilePart] = []
    shown = 0
    more = False
    rows = await ctx.session.execute(
        text("SELECT label, content FROM c2c.knowledge_document_parts WHERE document_id = :id ORDER BY position"),
        {"id": file_id},
    )
    for label, content in rows:
        if shown + len(content) > PREVIEW_CHARS and parts:
            more = True
            break
        parts.append(FilePart(label=label, content=content))
        shown += len(content)
    versions = [
        FileVersion(**r)
        for r in (
            await ctx.session.execute(
                text(
                    "SELECT v.version, v.size_bytes, v.created_at, coalesce(u.display_name, u.email) AS added_by"
                    " FROM c2c.knowledge_document_versions v LEFT JOIN c2c.users u ON u.id = v.created_by"
                    " WHERE v.document_id = :id ORDER BY v.version DESC"
                ),
                {"id": file_id},
            )
        ).mappings()
    ]
    return FileDetail(
        **{k: v for k, v in row.items() if k != "storage_path"},
        parts=parts,
        more_text=more,
        versions=versions,
        max_file_bytes=_max_bytes(),
    )


@router.get("/{file_id}/content", response_class=Response)
async def download_file(file_id: uuid.UUID, ctx: OrgContext = READ) -> Response:
    row = await _get(ctx, file_id)
    data = await storage.get(row["storage_path"])
    await _audit(ctx, "downloaded", file_id)
    await ctx.session.commit()
    plain = "".join(c if c.isascii() and (c.isalnum() or c in " ._-()") else "_" for c in row["name"])
    return Response(
        data,
        media_type=checks.MEDIA_TYPES[row["kind"]],
        # Always a download: an uploaded file must never open as a page of this site.
        headers={"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(row['name'])}"},
    )


@router.patch("/{file_id}", response_model=FileOut)
async def change_file(file_id: uuid.UUID, body: FilePatch, ctx: OrgContext = MANAGE) -> FileOut:
    row = await _get(ctx, file_id)
    folder = row["folder"] if body.folder is None else checks.clean_folder(body.folder)
    restricted = row["restricted"] if body.restricted is None else body.restricted
    try:
        await ctx.session.execute(
            text("UPDATE c2c.knowledge_documents SET folder = :f, restricted = :r WHERE id = :id AND org_id = :o"),
            {"f": folder, "r": restricted, "id": file_id, "o": ctx.org_id},
        )
    except IntegrityError as exc:
        raise Conflict("There is already a file with this name in this folder.", code="file_exists") from exc
    await _audit(ctx, "changed", file_id, moved=folder != row["folder"], restricted=restricted)
    out = FileOut(**{k: v for k, v in (await _get(ctx, file_id)).items() if k != "storage_path"})
    await ctx.session.commit()
    return out


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(file_id: uuid.UUID, ctx: OrgContext = MANAGE) -> Response:
    row = await _get(ctx, file_id)
    await ctx.session.execute(
        text("DELETE FROM c2c.knowledge_documents WHERE id = :id AND org_id = :o"), {"id": file_id, "o": ctx.org_id}
    )
    await _audit(ctx, "deleted", file_id)
    # Before the commit: if storage fails, the file stays listed and can be deleted again, instead of
    # looking deleted while a copy remains.
    await storage.remove(row["storage_path"])
    await ctx.session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
