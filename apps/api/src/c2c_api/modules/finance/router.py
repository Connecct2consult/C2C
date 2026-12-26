"""A company's financial records: income and expenses entered by hand (migration 0042).

Every route runs inside the caller's verified organisation and checks ``finance.records.read``
or ``finance.records.write``; the database checks both again with Row Level Security. Amounts are
exact (two decimals) and totals are given per currency, never added across currencies. Audit
entries carry the record id only, never amounts or descriptions.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select

from c2c_api.core import audit
from c2c_api.core.deps import OrgContext, require
from c2c_api.core.errors import AppError, NotFound
from c2c_api.db.models import Client, FinancialRecord, Project
from c2c_api.modules.finance import queries

router = APIRouter(prefix="/v1/orgs/{org_id}/finance", tags=["finance"])

READ = Depends(require("finance.records.read"))
WRITE = Depends(require("finance.records.write"))

Kind = Literal["income", "expense"]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
Category = Annotated[str, Field(min_length=1, max_length=80)]
Amount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
Description = Annotated[str, Field(max_length=1000)]

EARLIEST = date(2000, 1, 1)
MAX_SUMMARY_DAYS = 3 * 366 + 31  # a summary covers at most about three years


def _latest() -> date:
    return datetime.now(UTC).date() + timedelta(days=366)


def _check_date(d: date) -> date:
    if d < EARLIEST or d > _latest():
        raise ValueError("The date must be between 2000 and one year from today")
    return d


class _In(BaseModel):
    """Trims text; an empty optional field means 'no value'. Currency codes are upper-cased."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def _tidy(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = " ".join(v.split()) if "\n" not in v else v.strip()
            return v or None
        return v

    @field_validator("category", mode="before", check_fields=False)
    @classmethod
    def _one_line(cls, v: Any) -> Any:
        return (" ".join(v.split()) or None) if isinstance(v, str) else v

    @field_validator("currency", mode="before", check_fields=False)
    @classmethod
    def _upper(cls, v: Any) -> Any:
        return v.upper() if isinstance(v, str) else v

    @field_validator("entry_date", check_fields=False)
    @classmethod
    def _date(cls, v: date | None) -> date | None:
        return None if v is None else _check_date(v)


class RecordIn(_In):
    entry_date: date
    kind: Kind
    category: Category
    amount: Amount
    currency: Currency
    description: Description | None = None
    client_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None


class RecordPatch(_In):
    entry_date: date | None = None
    kind: Kind | None = None
    category: Category | None = None
    amount: Amount | None = None
    currency: Currency | None = None
    description: Description | None = None
    client_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None


class RecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    entry_date: date
    kind: Kind
    category: str
    amount: Decimal
    currency: str
    description: str | None
    client_id: uuid.UUID | None
    client_name: str | None = None
    project_id: uuid.UUID | None
    project_name: str | None = None
    created_at: datetime
    updated_at: datetime


class RecordPage(BaseModel):
    items: list[RecordOut]
    total: int


class MonthOut(BaseModel):
    month: date
    currency: str
    income: Decimal
    expense: Decimal
    net: Decimal
    count: int


class CategoryOut(BaseModel):
    kind: Kind
    category: str
    currency: str
    total: Decimal
    count: int


class Summary(BaseModel):
    """Totals for a period, worked out by the database. One line per currency: amounts in
    different currencies are never added together."""

    start: date
    end: date
    totals: list[MonthOut]
    months: list[MonthOut]
    categories: list[CategoryOut]


# ---------- helpers ----------
def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


async def _get(ctx: OrgContext, record_id: uuid.UUID) -> FinancialRecord:
    row = (
        await ctx.session.execute(
            select(FinancialRecord).where(FinancialRecord.id == record_id, FinancialRecord.org_id == ctx.org_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFound("Financial record not found")
    return row


async def _names(ctx: OrgContext, row: FinancialRecord) -> RecordOut:
    """The record with the names of its client and project (only ones the person may see)."""
    out = RecordOut.model_validate(row)
    if row.client_id:
        out.client_name = await ctx.session.scalar(
            select(Client.name).where(Client.id == row.client_id, Client.org_id == ctx.org_id)
        )
    if row.project_id:
        out.project_name = await ctx.session.scalar(
            select(Project.name).where(Project.id == row.project_id, Project.org_id == ctx.org_id)
        )
    return out


async def _check_links(ctx: OrgContext, client_id: uuid.UUID | None, project_id: uuid.UUID | None) -> None:
    """A link must be to a record of this company that the person can see (the database's
    composite foreign key refuses another company's in any case)."""
    for model, record_id, field, what in (
        (Client, client_id, "client_id", "Client"),
        (Project, project_id, "project_id", "Project"),
    ):
        if record_id is None:
            continue
        found = await ctx.session.scalar(select(model.id).where(model.id == record_id, model.org_id == ctx.org_id))
        if found is None:
            raise AppError(f"{what} not found in this organisation", code=f"invalid_{field}")


async def _audit(ctx: OrgContext, row: FinancialRecord, action: str) -> None:
    await audit.record(
        ctx.actor, f"finance.record.{action}", org_id=ctx.org_id, target_type="financial_record", target_id=row.id
    )


# ---------- records ----------
@router.get("/records", response_model=RecordPage)
async def list_records(
    start: date | None = None,
    end: date | None = None,
    kind: Kind | None = None,
    currency: Annotated[str | None, Query(pattern=r"^[A-Za-z]{3}$")] = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    client_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Words in the category or description")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    ctx: OrgContext = READ,
) -> RecordPage:
    where: list[Any] = [FinancialRecord.org_id == ctx.org_id]
    if start:
        where.append(FinancialRecord.entry_date >= start)
    if end:
        where.append(FinancialRecord.entry_date <= end)
    if kind:
        where.append(FinancialRecord.kind == kind)
    if currency:
        where.append(FinancialRecord.currency == currency.upper())
    if category and category.strip():
        where.append(FinancialRecord.category == " ".join(category.split()))
    if client_id:
        where.append(FinancialRecord.client_id == client_id)
    if project_id:
        where.append(FinancialRecord.project_id == project_id)
    if q and q.strip():
        pattern = _like(q.strip())
        where.append(
            or_(
                FinancialRecord.category.ilike(pattern, escape="\\"),
                FinancialRecord.description.ilike(pattern, escape="\\"),
            )
        )
    total = await ctx.session.scalar(select(func.count()).select_from(FinancialRecord).where(*where))
    rows = await ctx.session.execute(
        select(FinancialRecord, Client.name, Project.name)
        .outerjoin(Client, (Client.id == FinancialRecord.client_id) & (Client.org_id == FinancialRecord.org_id))
        .outerjoin(Project, (Project.id == FinancialRecord.project_id) & (Project.org_id == FinancialRecord.org_id))
        .where(*where)
        .order_by(FinancialRecord.entry_date.desc(), FinancialRecord.created_at.desc(), FinancialRecord.id)
        .limit(limit)
        .offset(offset)
    )
    items = []
    for row, client_name, project_name in rows.all():
        out = RecordOut.model_validate(row)
        out.client_name, out.project_name = client_name, project_name
        items.append(out)
    return RecordPage(items=items, total=total or 0)


@router.post("/records", response_model=RecordOut, status_code=status.HTTP_201_CREATED)
async def create_record(body: RecordIn, ctx: OrgContext = WRITE) -> RecordOut:
    await _check_links(ctx, body.client_id, body.project_id)
    row = FinancialRecord(org_id=ctx.org_id, created_by=ctx.actor.user.id, **body.model_dump())
    ctx.session.add(row)
    await ctx.session.flush()
    await ctx.session.refresh(row)
    out = await _names(ctx, row)  # before the commit ends the organisation context
    await _audit(ctx, row, "created")
    await ctx.session.commit()
    return out


@router.get("/records/{record_id}", response_model=RecordOut)
async def get_record(record_id: uuid.UUID, ctx: OrgContext = READ) -> RecordOut:
    return await _names(ctx, await _get(ctx, record_id))


@router.patch("/records/{record_id}", response_model=RecordOut)
async def update_record(record_id: uuid.UUID, body: RecordPatch, ctx: OrgContext = WRITE) -> RecordOut:
    row = await _get(ctx, record_id)
    data = body.model_dump(exclude_unset=True)
    for field in {"entry_date", "kind", "category", "amount", "currency"} & data.keys():
        if data[field] is None:
            raise AppError(f"{field} cannot be empty", code="validation_error")
    await _check_links(ctx, data.get("client_id"), data.get("project_id"))
    for k, v in data.items():
        setattr(row, k, v)
    await ctx.session.flush()
    await ctx.session.refresh(row)
    out = await _names(ctx, row)
    await _audit(ctx, row, "updated")
    await ctx.session.commit()
    return out


@router.delete("/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_record(record_id: uuid.UUID, ctx: OrgContext = WRITE) -> Response:
    row = await _get(ctx, record_id)
    await ctx.session.delete(row)
    await ctx.session.flush()
    await _audit(ctx, row, "deleted")
    await ctx.session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- totals ----------
def default_period(today: date | None = None) -> tuple[date, date]:
    """The last 12 months, this one included."""
    today = today or datetime.now(UTC).date()
    month = today.year * 12 + today.month - 1 - 11
    return date(month // 12, month % 12 + 1, 1), today


@router.get("/summary", response_model=Summary)
async def summary(start: date | None = None, end: date | None = None, ctx: OrgContext = READ) -> Summary:
    for d in (start, end):
        if d is not None and (d < EARLIEST or d > _latest()):
            raise AppError("Dates must be between 2000 and one year from today", code="invalid_dates")
    first, last = default_period()
    start, end = start or (first if end is None else default_period(end)[0]), end or last
    if end < start:
        raise AppError("The end date cannot be before the start date", code="invalid_dates")
    if (end - start).days > MAX_SUMMARY_DAYS:
        raise AppError("A summary can cover at most three years", code="invalid_dates")

    def month_out(t: queries.MonthTotal) -> MonthOut:
        return MonthOut(
            month=t.month, currency=t.currency, income=t.income, expense=t.expense, net=t.net, count=t.count
        )

    s, org = ctx.session, ctx.org_id
    return Summary(
        start=start,
        end=end,
        totals=[month_out(t) for t in await queries.overall(s, org, start, end)],
        months=[month_out(t) for t in await queries.monthly(s, org, start, end)],
        categories=[
            CategoryOut(kind=c.kind, category=c.category, currency=c.currency, total=c.total, count=c.count)  # type: ignore[arg-type]
            for c in await queries.by_category(s, org, start, end)
        ],
    )
