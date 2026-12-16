"""Platform (C2C staff) endpoints. Staff get no tenant rows through RLS; they see organisation
metadata only, via the c2c.platform_org_directory() function, and every access is audited."""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from c2c_api.core import audit
from c2c_api.core.deps import Actor, get_actor, require_mfa
from c2c_api.core.errors import Forbidden
from c2c_api.modules.sales.router import PipelineSummary, pipeline_summary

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


# ---------- founder overview ----------
class CustomerStats(BaseModel):
    """From the organisation directory (metadata only). Active = not deleted; members = the
    sum of active organisations' member counts; closed = organisations deleted in the window."""

    active_organisations: int
    active_members: int
    new_last_30_days: int
    new_previous_30_days: int
    closed_last_30_days: int


class EnquiryStats(BaseModel):
    """Website contact and booking enquiries. Awaiting reply = status still 'new'."""

    last_30_days: int
    previous_30_days: int
    awaiting_reply: int
    by_kind_last_30_days: dict[str, int]


class FounderOverview(BaseModel):
    """Each section is present only for staff holding its permission; null otherwise."""

    generated_at: datetime
    customers: CustomerStats | None
    enquiries: EnquiryStats | None
    sales: PipelineSummary | None


async def _has(actor: Actor, perm: str) -> bool:
    return bool((await actor.session.execute(text("SELECT c2c.has_platform_permission(:p)"), {"p": perm})).scalar())


@router.get("/overview", response_model=FounderOverview)
async def founder_overview(actor: Actor = Depends(get_actor)) -> FounderOverview:
    """Real counts only (spec Part 11: every metric from database records with a defined rule).
    Revenue, recurring revenue, churn and AI usage arrive with billing and AI phases."""
    require_mfa(actor)
    can = {p: await _has(actor, p) for p in ("platform.orgs.read", "platform.enquiries.read", "platform.sales.read")}
    if not any(can.values()):
        raise Forbidden("Missing permission: a C2C staff role")
    now = datetime.now(UTC)
    d30, d60 = now - timedelta(days=30), now - timedelta(days=60)

    customers = None
    if can["platform.orgs.read"]:
        orgs = (await actor.session.execute(text("SELECT * FROM c2c.platform_org_directory()"))).mappings().all()
        active = [o for o in orgs if o["deleted_at"] is None]
        customers = CustomerStats(
            active_organisations=len(active),
            active_members=sum(int(o["member_count"]) for o in active),
            new_last_30_days=sum(1 for o in orgs if o["created_at"] > d30),
            new_previous_30_days=sum(1 for o in orgs if d60 < o["created_at"] <= d30),
            closed_last_30_days=sum(1 for o in orgs if o["deleted_at"] is not None and o["deleted_at"] > d30),
        )

    enquiries = None
    if can["platform.enquiries.read"]:
        rows = (await actor.session.execute(text("SELECT * FROM c2c.platform_enquiry_counts()"))).mappings().all()
        by_kind: dict[str, int] = {}
        for r in rows:
            by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + int(r["last_30_days"])
        enquiries = EnquiryStats(
            last_30_days=sum(int(r["last_30_days"]) for r in rows),
            previous_30_days=sum(int(r["previous_30_days"]) for r in rows),
            awaiting_reply=sum(int(r["total"]) for r in rows if r["status"] == "new"),
            by_kind_last_30_days=by_kind,
        )

    sales = await pipeline_summary(actor) if can["platform.sales.read"] else None
    await audit.record(actor, "platform.overview.viewed", metadata={k: v for k, v in can.items()})
    await actor.session.commit()
    return FounderOverview(generated_at=now, customers=customers, enquiries=enquiries, sales=sales)
