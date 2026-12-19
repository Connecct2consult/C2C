"""Platform (C2C staff) endpoints. Staff get no tenant rows through RLS; they see organisation
metadata only, via the c2c.platform_org_directory() function, and every access is audited."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from c2c_api.core import audit
from c2c_api.core.deps import Actor, get_actor, require_mfa
from c2c_api.core.errors import AppError, Forbidden, NotFound
from c2c_api.modules.sales.router import PipelineSummary, pipeline_summary

router = APIRouter(prefix="/v1/platform", tags=["platform"])


class OrgDirectoryEntry(BaseModel):
    id: str
    name: str
    slug: str
    created_at: datetime
    deleted_at: datetime | None
    member_count: int
    credits_balance: float = 0
    credits_reserved: float = 0
    # AI use in the last 30 days (usage records, E4-6).
    ai_calls_30d: int = 0
    ai_units_30d: float = 0


@router.get("/orgs", response_model=list[OrgDirectoryEntry])
async def org_directory(actor: Actor = Depends(get_actor)) -> list[OrgDirectoryEntry]:
    require_mfa(actor)  # every C2C staff tool needs two-factor sign-in (D-27)
    try:
        rows = (await actor.session.execute(text("SELECT * FROM c2c.platform_org_directory()"))).mappings().all()
        wallets = {
            w["org_id"]: w
            for w in (await actor.session.execute(text("SELECT * FROM c2c.platform_credit_wallets()"))).mappings()
        }
        usage = {
            u["org_id"]: u
            for u in (await actor.session.execute(text("SELECT * FROM c2c.platform_ai_usage(30)"))).mappings()
        }
    except DBAPIError as exc:
        if "platform_permission_denied" in str(exc.orig):
            raise Forbidden("Missing permission: platform.orgs.read") from exc
        raise
    await audit.record(actor, "platform.orgs.listed", metadata={"count": len(rows)})
    await actor.session.commit()
    out = []
    for r in rows:
        w, u = wallets.get(r["id"]), usage.get(r["id"])
        out.append(
            OrgDirectoryEntry(
                **{**r, "id": str(r["id"])},
                credits_balance=float(w["balance"]) if w else 0,
                credits_reserved=float(w["reserved"]) if w else 0,
                ai_calls_30d=int(u["calls"]) if u else 0,
                ai_units_30d=float(round(u["units"], 3)) if u else 0,
            )
        )
    return out


# ---------- AI credits (E2-7) ----------
class CreditAdjustIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Positive adds credits, negative removes them.
    amount: Annotated[Decimal, Field(ge=-100000, le=100000, decimal_places=3)]
    reason: Annotated[str, Field(min_length=3, max_length=300)]


class CreditAdjustOut(BaseModel):
    applied: bool  # false = this exact request was already recorded (same Idempotency-Key)
    balance: float
    reserved: float


@router.post("/orgs/{org_id}/credits", response_model=CreditAdjustOut)
async def adjust_credits(
    org_id: uuid.UUID,
    body: CreditAdjustIn,
    actor: Actor = Depends(get_actor),
    idempotency_key: Annotated[str | None, Header(min_length=8, max_length=100)] = None,
) -> CreditAdjustOut:
    """Adds or removes an organisation's AI credits, with a reason (staff with
    platform.config.manage). Send the same Idempotency-Key again and nothing is added twice."""
    require_mfa(actor)
    if body.amount == 0:
        raise AppError("The amount cannot be zero", code="validation_error")
    key = f"adjust:{idempotency_key or uuid.uuid4()}"
    try:
        row = (
            (
                await actor.session.execute(
                    text("SELECT * FROM c2c.credit_adjust(:org, :amount, :reason, :key)"),
                    {"org": org_id, "amount": body.amount, "reason": body.reason.strip(), "key": key},
                )
            )
            .mappings()
            .one()
        )
    except DBAPIError as exc:
        message = str(exc.orig)
        if "platform_permission_denied" in message:
            raise Forbidden("Missing permission: platform.config.manage") from exc
        if "credit_org_not_found" in message:
            raise NotFound("Organisation not found") from exc
        if "credit_invalid_amount" in message:
            raise AppError("Give a non-zero amount and a reason", code="validation_error") from exc
        raise
    if row["applied"]:
        await audit.record(
            actor,
            "platform.credits.adjusted",
            target_type="organization",
            target_id=org_id,
            metadata={"amount": str(body.amount), "reason": body.reason.strip()[:300]},
        )
    await actor.session.commit()
    return CreditAdjustOut(
        applied=row["applied"], balance=float(row["new_balance"]), reserved=float(row["new_reserved"])
    )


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
