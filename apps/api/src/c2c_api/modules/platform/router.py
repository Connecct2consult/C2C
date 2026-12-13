"""Platform (C2C staff) endpoints. Staff get no tenant rows through RLS; they see organisation
metadata only, via the c2c.platform_org_directory() function, and every access is audited."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from c2c_api.core import audit
from c2c_api.core.deps import Actor, get_actor, require_mfa
from c2c_api.core.errors import Forbidden

router = APIRouter(prefix="/v1/platform", tags=["platform"])


class OrgDirectoryEntry(BaseModel):
    id: str
    name: str
    slug: str
    created_at: datetime
    deleted_at: datetime | None
    member_count: int


@router.get("/orgs", response_model=list[OrgDirectoryEntry])
async def org_directory(actor: Actor = Depends(get_actor)) -> list[OrgDirectoryEntry]:
    require_mfa(actor)  # every C2C staff tool needs two-factor sign-in (D-27)
    try:
        rows = (await actor.session.execute(text("SELECT * FROM c2c.platform_org_directory()"))).mappings().all()
    except DBAPIError as exc:
        if "platform_permission_denied" in str(exc.orig):
            raise Forbidden("Missing permission: platform.orgs.read") from exc
        raise
    await audit.record(actor, "platform.orgs.listed", metadata={"count": len(rows)})
    await actor.session.commit()
    return [OrgDirectoryEntry(**{**r, "id": str(r["id"])}) for r in rows]


class AuditEntry(BaseModel):
    id: int
    created_at: datetime
    action: str
    actor_email: str | None  # None = operator command line
    target_type: str | None
    target_email: str | None
    metadata: dict[str, Any]


@router.get("/audit", response_model=list[AuditEntry])
async def staff_audit_log(actor: Actor = Depends(get_actor), limit: int = Query(100, ge=1, le=500)) -> list[AuditEntry]:
    """Staff-level events only (role grants, staff tool use); never customer activity."""
    require_mfa(actor)
    try:
        rows = (
            (await actor.session.execute(text("SELECT * FROM c2c.platform_audit_log(:n)"), {"n": limit}))
            .mappings()
            .all()
        )
    except DBAPIError as exc:
        if "platform_permission_denied" in str(exc.orig):
            raise Forbidden("Missing permission: platform.audit.read") from exc
        raise
    await audit.record(actor, "platform.audit.viewed", metadata={"count": len(rows)})
    await actor.session.commit()
    return [AuditEntry(**r) for r in rows]
