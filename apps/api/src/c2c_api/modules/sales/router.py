"""Sales pipeline (CRM) for C2C staff: leads, follow-ups and activities (Phase 3 step 4, E9-2).

Leads are C2C's own prospects, not customer data. Every route needs two-factor sign-in (D-27)
and a platform.sales.* permission; the database checks the permission again with Row Level
Security (migration 0008). Audit entries carry lead ids only, never names or contact details.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import DBAPIError

from c2c_api.core import audit, notify
from c2c_api.core.deps import Actor, get_actor, require_mfa
from c2c_api.core.errors import AppError, Conflict, Forbidden, NotFound
from c2c_api.db.models import SalesActivity, SalesLead

router = APIRouter(prefix="/v1/platform/sales", tags=["sales"])

Stage = Literal["new", "contacted", "meeting", "proposal", "won", "lost"]
Source = Literal["website_contact", "website_consultation", "referral", "event", "outbound", "other"]
Interest = Literal["advisory", "ai", "solutions", "other"]
ActivityKind = Literal["note", "call", "email", "meeting", "proposal"]
OPEN_STAGES: tuple[str, ...] = ("new", "contacted", "meeting", "proposal")
CLOSED_STAGES: tuple[str, ...] = ("won", "lost")

Name = Annotated[str, Field(min_length=2, max_length=120)]
Company = Annotated[str, Field(max_length=160)]
Phone = Annotated[str, Field(max_length=40)]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Notes = Annotated[str, Field(max_length=4000)]
Reason = Annotated[str, Field(max_length=500)]


# ---------- access ----------
async def staff_actor(actor: Actor = Depends(get_actor)) -> Actor:
    require_mfa(actor)  # every C2C staff tool needs two-factor sign-in (D-27)
    return actor


async def _need(actor: Actor, perm: str) -> None:
    allowed = (await actor.session.execute(text("SELECT c2c.has_platform_permission(:p)"), {"p": perm})).scalar()
    if not allowed:
        raise Forbidden(f"Missing permission: {perm}")


def need(perm: str) -> Any:
    async def dep(actor: Actor = Depends(staff_actor)) -> Actor:
        await _need(actor, perm)
        return actor

    return Depends(dep)


READ = need("platform.sales.read")
WRITE = need("platform.sales.write")
DELETE = need("platform.sales.delete")


# ---------- schemas ----------
class _In(BaseModel):
    """Trims text; an empty optional field means 'no value'. Currency codes are upper-cased."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def _tidy(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @field_validator("currency", mode="before", check_fields=False)
    @classmethod
    def _upper(cls, v: Any) -> Any:
        return v.upper() if isinstance(v, str) else v


class LeadIn(_In):
    name: Name
    company: Company | None = None
    email: EmailStr | None = None
    phone: Phone | None = None
    source: Source = "other"
    interest: Interest = "other"
    stage: Stage = "new"
    estimated_value: Money | None = None
    currency: Currency | None = None
    next_follow_up: date | None = None
    owner_id: uuid.UUID | None = None
    lost_reason: Reason | None = None
    notes: Notes | None = None


class LeadPatch(_In):
    name: Name | None = None
    company: Company | None = None
    email: EmailStr | None = None
    phone: Phone | None = None
    source: Source | None = None
    interest: Interest | None = None
    stage: Stage | None = None
    estimated_value: Money | None = None
    currency: Currency | None = None
    next_follow_up: date | None = None
    owner_id: uuid.UUID | None = None
    lost_reason: Reason | None = None
    notes: Notes | None = None


class StaffOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str | None
    role: str


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    company: str | None
    email: str | None
    phone: str | None
    source: Source
    interest: Interest
    stage: Stage
    estimated_value: Decimal | None
    currency: str | None
    next_follow_up: date | None
    owner_id: uuid.UUID | None
    owner_name: str | None = None
    enquiry_id: uuid.UUID | None
    lost_reason: str | None
    notes: str | None
    stage_changed_at: datetime
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LeadPage(BaseModel):
    items: list[LeadOut]
    total: int


class ActivityIn(_In):
    kind: ActivityKind
    summary: Annotated[str, Field(min_length=1, max_length=2000)]
    happened_at: datetime | None = None


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: ActivityKind
    summary: str
    happened_at: datetime
    created_by: uuid.UUID | None
    created_by_name: str | None = None


class LeadDetail(LeadOut):
    activities: list[ActivityOut]


class Amount(BaseModel):
    currency: str
    amount: Decimal


class Conversion(BaseModel):
    won: int
    lost: int
    rate: float | None  # won / (won + lost); None when nothing has closed


class PipelineSummary(BaseModel):
    """Counted from the leads table. Rules: open = new, contacted, meeting or proposal;
    conversion = won / (won + lost) among leads closed in the window; values are the estimates
    staff entered, totalled per currency (never converted)."""

    today: date
    by_stage: dict[str, int]
    by_source: dict[str, int]
    open_leads: int
    open_value: list[Amount]
    new_last_30_days: int
    new_previous_30_days: int
    conversion_last_90_days: Conversion
    conversion_all_time: Conversion
    follow_ups_overdue: int
    follow_ups_next_7_days: int


# ---------- helpers ----------
def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


async def _staff(actor: Actor) -> dict[uuid.UUID, StaffOut]:
    rows = (await actor.session.execute(text("SELECT * FROM c2c.platform_staff()"))).mappings().all()
    out: dict[uuid.UUID, StaffOut] = {}
    for r in rows:
        out.setdefault(r["id"], StaffOut(**r))  # someone holding two roles is listed once
    return out


def _name(staff: dict[uuid.UUID, StaffOut], user_id: uuid.UUID | None) -> str | None:
    s = staff.get(user_id) if user_id else None
    return (s.display_name or s.email) if s else None


def _lead_out(row: SalesLead, staff: dict[uuid.UUID, StaffOut]) -> LeadOut:
    out = LeadOut.model_validate(row)
    out.owner_name = _name(staff, row.owner_id)
    return out


async def _get(actor: Actor, lead_id: uuid.UUID) -> SalesLead:
    row = (await actor.session.execute(select(SalesLead).where(SalesLead.id == lead_id))).scalar_one_or_none()
    if row is None:
        raise NotFound("Lead not found")
    return row


def _check(row: SalesLead, staff: dict[uuid.UUID, StaffOut]) -> None:
    if row.owner_id is not None and row.owner_id not in staff:
        raise AppError("The owner must be a C2C staff member", code="invalid_owner_id")
    if row.estimated_value is not None and row.currency is None:
        raise AppError("Choose the currency of the estimated value", code="currency_required")
    if row.estimated_value is None:
        row.currency = None
    if row.stage != "lost":
        row.lost_reason = None


async def _tell_owner(actor: Actor, row: SalesLead) -> None:
    """A lead given to someone else: tell them (no names in the notification, only a link)."""
    if row.owner_id is not None and row.owner_id != actor.user.id:
        await notify.staff(
            actor.session,
            "staff.lead_assigned",
            permission="platform.sales.read",
            entity_id=row.id,
            only_user=row.owner_id,
        )


async def _commit_audit(actor: Actor, action: str, lead_id: uuid.UUID) -> None:
    await audit.record(actor, f"platform.sales.{action}", target_type="sales_lead", target_id=lead_id)
    await actor.session.commit()


# ---------- staff ----------
@router.get("/staff", response_model=list[StaffOut])
async def list_staff(actor: Actor = READ) -> list[StaffOut]:
    """People who can own leads (anyone holding a C2C staff role)."""
    return list((await _staff(actor)).values())


# ---------- leads ----------
@router.get("/leads", response_model=LeadPage)
async def list_leads(
    q: Annotated[str | None, Query(max_length=100, description="Words in name, company or email")] = None,
    stage: Stage | None = None,
    source: Source | None = None,
    owner_id: uuid.UUID | None = None,
    open_only: bool = False,
    follow_up: Annotated[Literal["overdue", "next_7_days"] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    actor: Actor = READ,
) -> LeadPage:
    stmt = select(SalesLead)
    if q and q.strip():
        pattern = _like(q.strip())
        stmt = stmt.where(
            or_(*(c.ilike(pattern, escape="\\") for c in (SalesLead.name, SalesLead.company, SalesLead.email)))
        )
    if stage:
        stmt = stmt.where(SalesLead.stage == stage)
    if source:
        stmt = stmt.where(SalesLead.source == source)
    if owner_id:
        stmt = stmt.where(SalesLead.owner_id == owner_id)
    if open_only or follow_up:
        stmt = stmt.where(SalesLead.stage.in_(OPEN_STAGES))
    today = datetime.now(UTC).date()
    if follow_up == "overdue":
        stmt = stmt.where(SalesLead.next_follow_up < today)
    elif follow_up == "next_7_days":
        stmt = stmt.where(SalesLead.next_follow_up.between(today, today + timedelta(days=7)))
    total = (await actor.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    order = (
        (SalesLead.next_follow_up.asc().nulls_last(), SalesLead.created_at.desc())
        if follow_up
        else (SalesLead.created_at.desc(), SalesLead.id)
    )
    rows = (await actor.session.execute(stmt.order_by(*order).limit(limit).offset(offset))).scalars().all()
    staff = await _staff(actor)
    return LeadPage(items=[_lead_out(r, staff) for r in rows], total=total)


@router.post("/leads", response_model=LeadOut, status_code=status.HTTP_201_CREATED)
async def create_lead(body: LeadIn, actor: Actor = WRITE) -> LeadOut:
    data = body.model_dump()
    if "owner_id" not in body.model_fields_set:
        data["owner_id"] = actor.user.id  # whoever adds a lead owns it unless they choose someone
    row = SalesLead(created_by=actor.user.id, **data)
    staff = await _staff(actor)
    _check(row, staff)
    actor.session.add(row)
    await actor.session.flush()
    await actor.session.refresh(row)
    out = _lead_out(row, staff)
    await _tell_owner(actor, row)
    await _commit_audit(actor, "lead_created", row.id)
    return out


@router.get("/leads/{lead_id}", response_model=LeadDetail)
async def get_lead(lead_id: uuid.UUID, actor: Actor = READ) -> LeadDetail:
    row = await _get(actor, lead_id)
    acts = (
        (
            await actor.session.execute(
                select(SalesActivity)
                .where(SalesActivity.lead_id == lead_id)
                .order_by(SalesActivity.happened_at.desc(), SalesActivity.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    staff = await _staff(actor)
    activities = []
    for a in acts:
        item = ActivityOut.model_validate(a)
        item.created_by_name = _name(staff, a.created_by)
        activities.append(item)
    return LeadDetail(**_lead_out(row, staff).model_dump(), activities=activities)


@router.patch("/leads/{lead_id}", response_model=LeadOut)
async def update_lead(lead_id: uuid.UUID, body: LeadPatch, actor: Actor = WRITE) -> LeadOut:
    row = await _get(actor, lead_id)
    data = body.model_dump(exclude_unset=True)
    for field in {"name", "source", "interest", "stage"} & data.keys():
        if data[field] is None:
            raise AppError(f"{field} cannot be empty", code="validation_error")
    old_owner = row.owner_id
    for k, v in data.items():
        setattr(row, k, v)
    staff = await _staff(actor)
    _check(row, staff)
    await actor.session.flush()
    await actor.session.refresh(row)
    out = _lead_out(row, staff)
    if row.owner_id != old_owner:
        await _tell_owner(actor, row)
    await _commit_audit(actor, "lead_updated", row.id)
    return out


@router.delete("/leads/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lead(lead_id: uuid.UUID, actor: Actor = DELETE) -> Response:
    """Its activities go with it. The website enquiry it came from is kept."""
    row = await _get(actor, lead_id)
    await actor.session.delete(row)
    await actor.session.flush()
    await _commit_audit(actor, "lead_deleted", lead_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- activities ----------
@router.post("/leads/{lead_id}/activities", response_model=ActivityOut, status_code=status.HTTP_201_CREATED)
async def add_activity(lead_id: uuid.UUID, body: ActivityIn, actor: Actor = WRITE) -> ActivityOut:
    await _get(actor, lead_id)
    data = body.model_dump(exclude_none=True)
    if body.happened_at and body.happened_at > datetime.now(UTC) + timedelta(minutes=5):
        raise AppError("An activity cannot be in the future; use the follow-up date", code="future_activity")
    row = SalesActivity(lead_id=lead_id, created_by=actor.user.id, **data)
    actor.session.add(row)
    await actor.session.flush()
    await actor.session.refresh(row)
    out = ActivityOut.model_validate(row)
    out.created_by_name = _name(await _staff(actor), row.created_by)
    await audit.record(
        actor,
        "platform.sales.activity_logged",
        target_type="sales_lead",
        target_id=lead_id,
        metadata={"activity_id": str(row.id), "kind": row.kind},
    )
    await actor.session.commit()
    return out


@router.delete("/leads/{lead_id}/activities/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_activity(lead_id: uuid.UUID, activity_id: uuid.UUID, actor: Actor = DELETE) -> Response:
    row = (
        await actor.session.execute(
            select(SalesActivity).where(SalesActivity.id == activity_id, SalesActivity.lead_id == lead_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFound("Activity not found")
    await actor.session.delete(row)
    await actor.session.flush()
    await audit.record(
        actor,
        "platform.sales.activity_deleted",
        target_type="sales_lead",
        target_id=lead_id,
        metadata={"activity_id": str(activity_id)},
    )
    await actor.session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- website enquiry -> lead ----------
@router.post("/from-enquiry/{enquiry_id}", response_model=LeadOut, status_code=status.HTTP_201_CREATED)
async def lead_from_enquiry(enquiry_id: uuid.UUID, actor: Actor = Depends(staff_actor)) -> LeadOut:
    """Copies the enquiry into a new lead owned by the caller and marks the enquiry in progress.
    Needs platform.enquiries.read and platform.sales.write (checked inside the database)."""
    try:
        lead_id = (
            await actor.session.execute(text("SELECT c2c.platform_enquiry_to_lead(:e)"), {"e": enquiry_id})
        ).scalar_one()
    except DBAPIError as exc:
        msg = str(exc.orig)
        await actor.session.rollback()
        if "platform_permission_denied" in msg:
            raise Forbidden("Missing permission: platform.sales.write or platform.enquiries.read") from exc
        if "enquiry_not_found" in msg:
            raise NotFound("Enquiry not found") from exc
        if "enquiry_already_converted" in msg:
            raise Conflict("This enquiry is already a lead", code="enquiry_already_converted") from exc
        raise
    row = await _get(actor, lead_id)
    out = _lead_out(row, await _staff(actor))
    await audit.record(
        actor,
        "platform.sales.lead_from_enquiry",
        target_type="sales_lead",
        target_id=lead_id,
        metadata={"enquiry_id": str(enquiry_id)},
    )
    await actor.session.commit()
    return out


# ---------- summary ----------
async def pipeline_summary(actor: Actor) -> PipelineSummary:
    """The pipeline numbers. Callers must already have checked platform.sales.read."""
    s = actor.session
    today = datetime.now(UTC).date()
    now = datetime.now(UTC)

    by_stage = {k: v for k, v in (await s.execute(select(SalesLead.stage, func.count()).group_by(SalesLead.stage)))}
    by_source = {k: v for k, v in (await s.execute(select(SalesLead.source, func.count()).group_by(SalesLead.source)))}
    values = await s.execute(
        select(SalesLead.currency, func.sum(SalesLead.estimated_value))
        .where(SalesLead.stage.in_(OPEN_STAGES), SalesLead.estimated_value.is_not(None))
        .group_by(SalesLead.currency)
        .order_by(SalesLead.currency)
    )

    async def count(*where: Any) -> int:
        return int((await s.execute(select(func.count()).select_from(SalesLead).where(*where))).scalar_one())

    async def conversion(since: datetime | None) -> Conversion:
        window = [SalesLead.closed_at >= since] if since else []
        won = await count(SalesLead.stage == "won", *window)
        lost = await count(SalesLead.stage == "lost", *window)
        return Conversion(won=won, lost=lost, rate=round(won / (won + lost), 4) if won + lost else None)

    open_ = SalesLead.stage.in_(OPEN_STAGES)
    return PipelineSummary(
        today=today,
        by_stage=by_stage,
        by_source=by_source,
        open_leads=sum(n for k, n in by_stage.items() if k in OPEN_STAGES),
        # The database keeps a currency on every valued lead, so neither is ever empty here.
        open_value=[Amount(currency=c, amount=a) for c, a in values.all() if c is not None and a is not None],
        new_last_30_days=await count(SalesLead.created_at > now - timedelta(days=30)),
        new_previous_30_days=await count(
            SalesLead.created_at <= now - timedelta(days=30), SalesLead.created_at > now - timedelta(days=60)
        ),
        conversion_last_90_days=await conversion(now - timedelta(days=90)),
        conversion_all_time=await conversion(None),
        follow_ups_overdue=await count(open_, SalesLead.next_follow_up < today),
        follow_ups_next_7_days=await count(open_, SalesLead.next_follow_up.between(today, today + timedelta(days=7))),
    )


@router.get("/summary", response_model=PipelineSummary)
async def get_summary(actor: Actor = READ) -> PipelineSummary:
    return await pipeline_summary(actor)
