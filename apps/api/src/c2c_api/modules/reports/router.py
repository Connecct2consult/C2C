"""Saved business reports of an organisation (Phase 3 step 7, backlog E9-6).

A report is built once, when someone asks for it: the API counts the organisation's own records
for the chosen dates and stores the numbers with the ids of the records behind them (spec Part 15:
reports keep links to their source data). It is never recalculated or edited afterwards, so the
page always shows what was true when it was made. Every number is defined in the metric
catalogue (modules/metrics, area "reports").

Dates are UTC calendar days. "Created in the period" uses each record's created_at; "due in the
period" uses its due date. Work due in the period is counted as finished *now* (when the report
was made), and, from content version 2 on, as finished on time (on or before its due date), late,
or on a day not known (finished before finishing days were kept, migration 0036).
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import ColumnElement, func, select

from c2c_api.core import audit
from c2c_api.core.deps import OrgContext, require
from c2c_api.core.errors import AppError, NotFound
from c2c_api.db.models import BusinessReport, Client, Deliverable, Project, ServiceRequest
from c2c_api.modules.billing.features import require_feature
from c2c_api.modules.business.router import OPEN_DELIVERABLE, OPEN_PROJECT, BusinessSummary, _summary

router = APIRouter(prefix="/v1/orgs/{org_id}/reports", tags=["reports"])

READ = Depends(require("business.read"))
WRITE = Depends(require("business.write"))
DELETE = Depends(require("business.delete"))

MAX_DAYS = 366  # the longest period one report covers (also checked by the database)
LIST_LIMIT = 100  # records listed per section; the counts always include every record
FINISHED_PROJECT = ("completed",)
FINISHED_DELIVERABLE = ("delivered", "accepted")
CONTENT_VERSION = 2  # 2: on time and late (E9-6)


# ---------- schemas ----------
class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, Field(min_length=2, max_length=200)]
    period_start: date
    period_end: date

    @field_validator("title", mode="before")
    @classmethod
    def _trim(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v

    @model_validator(mode="after")
    def _period(self) -> "ReportIn":
        if self.period_end < self.period_start:
            raise ValueError("The end date cannot be before the start date")
        if (self.period_end - self.period_start).days > MAX_DAYS:
            raise ValueError(f"A report can cover at most {MAX_DAYS} days")
        if self.period_start < date(2000, 1, 1):
            raise ValueError("The start date is too early")
        return self


class ReportItem(BaseModel):
    """One record behind a number: enough to name it and open it. `date` is the day it was
    created (created lists) or its due date (due and overdue lists)."""

    kind: Literal["client", "project", "request", "deliverable"]
    id: uuid.UUID
    title: str
    status: str
    date: date


class ReportMetrics(BaseModel):
    """The numbers in a report. Definitions: GET /v1/metrics, area 'reports'."""

    clients_created: int
    projects_created: int
    requests_created: int
    deliverables_created: int
    requests_by_category: dict[str, int]
    requests_by_priority: dict[str, int]
    projects_due: int
    projects_due_finished: int
    deliverables_due: int
    deliverables_due_finished: int
    # Version 2 on (None in older reports): of the finished work due in the period.
    projects_due_on_time: int | None = None
    projects_due_late: int | None = None
    deliverables_due_on_time: int | None = None
    deliverables_due_late: int | None = None
    due_finished_day_unknown: int | None = None
    overdue_open: int
    status_now: BusinessSummary


class ReportLists(BaseModel):
    clients_created: list[ReportItem]
    projects_created: list[ReportItem]
    requests_created: list[ReportItem]
    deliverables_created: list[ReportItem]
    due_in_period: list[ReportItem]
    overdue_open: list[ReportItem]


class ReportContent(BaseModel):
    version: int
    generated_on: date
    metrics: ReportMetrics
    lists: ReportLists
    truncated: list[str]  # names of lists cut at LIST_LIMIT records (their counts are complete)


class ReportSummaryOut(BaseModel):
    id: uuid.UUID
    title: str
    period_start: date
    period_end: date
    created_at: datetime
    created_by: uuid.UUID


class ReportOut(ReportSummaryOut):
    content: ReportContent


class ReportPage(BaseModel):
    items: list[ReportSummaryOut]
    total: int


# ---------- building a report ----------
def _finished_day(model: Any) -> Any:
    """The UTC day the work was finished."""
    return func.date(func.timezone("UTC", model.completed_at))


def _on_time(model: Any) -> ColumnElement[bool]:
    return model.completed_at.is_not(None) & (_finished_day(model) <= model.due_date)


def _late(model: Any) -> ColumnElement[bool]:
    return model.completed_at.is_not(None) & (_finished_day(model) > model.due_date)


def _bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """[start 00:00 UTC, the day after end 00:00 UTC)."""
    return datetime.combine(start, time.min, UTC), datetime.combine(end + timedelta(days=1), time.min, UTC)


async def _build(ctx: OrgContext, start: date, end: date) -> ReportContent:
    s, org = ctx.session, ctx.org_id
    today = datetime.now(UTC).date()
    lo, hi = _bounds(start, end)
    truncated: list[str] = []

    async def count(model: Any, *where: ColumnElement[bool]) -> int:
        stmt = select(func.count()).select_from(model).where(model.org_id == org, *where)
        return int((await s.execute(stmt)).scalar_one())

    async def grouped(column: Any, *where: ColumnElement[bool]) -> dict[str, int]:
        stmt = select(column, func.count()).where(ServiceRequest.org_id == org, *where).group_by(column)
        return {k: int(n) for k, n in (await s.execute(stmt)).all()}

    async def items(name: str, stmt: Any, kind: str, title: str, when: str) -> list[ReportItem]:
        rows = (await s.execute(stmt.limit(LIST_LIMIT + 1))).scalars().all()
        if len(rows) > LIST_LIMIT:
            truncated.append(name)
        return [
            ReportItem(
                kind=kind,  # type: ignore[arg-type]
                id=r.id,
                title=getattr(r, title),
                status=r.status,
                date=getattr(r, when).date() if when == "created_at" else getattr(r, when),
            )
            for r in rows[:LIST_LIMIT]
        ]

    def created(model: Any) -> list[ColumnElement[bool]]:
        return [model.created_at >= lo, model.created_at < hi]

    def created_list(model: Any) -> Any:
        return select(model).where(model.org_id == org, *created(model)).order_by(model.created_at, model.id)

    proj_due = [Project.due_date.between(start, end)]
    deliv_due = [Deliverable.due_date.between(start, end)]
    proj_done = [*proj_due, Project.status.in_(FINISHED_PROJECT)]
    deliv_done = [*deliv_due, Deliverable.status.in_(FINISHED_DELIVERABLE)]
    proj_overdue = [Project.status.in_(OPEN_PROJECT), Project.due_date < today]
    deliv_overdue = [Deliverable.status.in_(OPEN_DELIVERABLE), Deliverable.due_date < today]

    metrics = ReportMetrics(
        clients_created=await count(Client, *created(Client)),
        projects_created=await count(Project, *created(Project)),
        requests_created=await count(ServiceRequest, *created(ServiceRequest)),
        deliverables_created=await count(Deliverable, *created(Deliverable)),
        requests_by_category=await grouped(ServiceRequest.category, *created(ServiceRequest)),
        requests_by_priority=await grouped(ServiceRequest.priority, *created(ServiceRequest)),
        projects_due=await count(Project, *proj_due),
        projects_due_finished=await count(Project, *proj_due, Project.status.in_(FINISHED_PROJECT)),
        deliverables_due=await count(Deliverable, *deliv_due),
        deliverables_due_finished=await count(Deliverable, *deliv_due, Deliverable.status.in_(FINISHED_DELIVERABLE)),
        projects_due_on_time=await count(Project, *proj_done, _on_time(Project)),
        projects_due_late=await count(Project, *proj_done, _late(Project)),
        deliverables_due_on_time=await count(Deliverable, *deliv_done, _on_time(Deliverable)),
        deliverables_due_late=await count(Deliverable, *deliv_done, _late(Deliverable)),
        due_finished_day_unknown=await count(Project, *proj_done, Project.completed_at.is_(None))
        + await count(Deliverable, *deliv_done, Deliverable.completed_at.is_(None)),
        overdue_open=await count(Project, *proj_overdue) + await count(Deliverable, *deliv_overdue),
        status_now=await _summary(ctx),
    )

    due = await items(
        "due_in_period",
        select(Project).where(Project.org_id == org, *proj_due).order_by(Project.due_date, Project.id),
        "project",
        "name",
        "due_date",
    ) + await items(
        "due_in_period",
        select(Deliverable).where(Deliverable.org_id == org, *deliv_due).order_by(Deliverable.due_date, Deliverable.id),
        "deliverable",
        "title",
        "due_date",
    )
    overdue = await items(
        "overdue_open",
        select(Project).where(Project.org_id == org, *proj_overdue).order_by(Project.due_date, Project.id),
        "project",
        "name",
        "due_date",
    ) + await items(
        "overdue_open",
        select(Deliverable)
        .where(Deliverable.org_id == org, *deliv_overdue)
        .order_by(Deliverable.due_date, Deliverable.id),
        "deliverable",
        "title",
        "due_date",
    )
    lists = ReportLists(
        clients_created=await items("clients_created", created_list(Client), "client", "name", "created_at"),
        projects_created=await items("projects_created", created_list(Project), "project", "name", "created_at"),
        requests_created=await items(
            "requests_created", created_list(ServiceRequest), "request", "title", "created_at"
        ),
        deliverables_created=await items(
            "deliverables_created", created_list(Deliverable), "deliverable", "title", "created_at"
        ),
        due_in_period=sorted(due, key=lambda i: (i.date, i.title.lower())),
        overdue_open=sorted(overdue, key=lambda i: (i.date, i.title.lower())),
    )
    return ReportContent(
        version=CONTENT_VERSION,
        generated_on=today,
        metrics=metrics,
        lists=lists,
        truncated=sorted(set(truncated)),
    )


def _summary_out(r: BusinessReport) -> ReportSummaryOut:
    return ReportSummaryOut(
        id=r.id,
        title=r.title,
        period_start=r.period_start,
        period_end=r.period_end,
        created_at=r.created_at,
        created_by=r.created_by,
    )


def _out(r: BusinessReport) -> ReportOut:
    return ReportOut(**_summary_out(r).model_dump(), content=ReportContent.model_validate(r.content))


async def _get(ctx: OrgContext, report_id: uuid.UUID) -> BusinessReport:
    row = (
        await ctx.session.execute(
            select(BusinessReport).where(BusinessReport.id == report_id, BusinessReport.org_id == ctx.org_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFound("Report not found")
    return row


# ---------- routes ----------
@router.get("", response_model=ReportPage)
async def list_reports(
    ctx: OrgContext = READ,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> ReportPage:
    base = select(BusinessReport).where(BusinessReport.org_id == ctx.org_id)
    total = (await ctx.session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (
        (
            await ctx.session.execute(
                base.order_by(BusinessReport.created_at.desc(), BusinessReport.id).limit(limit).offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return ReportPage(items=[_summary_out(r) for r in rows], total=total)


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
async def create_report(body: ReportIn, ctx: OrgContext = WRITE) -> ReportOut:
    await require_feature(ctx, "reports")
    if body.period_start > datetime.now(UTC).date():
        raise AppError("The period cannot start in the future", code="invalid_period")
    content = await _build(ctx, body.period_start, body.period_end)
    row = BusinessReport(
        org_id=ctx.org_id,
        title=body.title,
        period_start=body.period_start,
        period_end=body.period_end,
        content=content.model_dump(mode="json"),
        created_by=ctx.actor.user.id,
    )
    ctx.session.add(row)
    await ctx.session.flush()
    await ctx.session.refresh(row)
    await audit.record(ctx.actor, "business.report.created", org_id=ctx.org_id, target_type="report", target_id=row.id)
    await ctx.session.commit()
    return _out(row)


@router.get("/{report_id}", response_model=ReportOut)
async def get_report(report_id: uuid.UUID, ctx: OrgContext = READ) -> ReportOut:
    return _out(await _get(ctx, report_id))


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_report(report_id: uuid.UUID, ctx: OrgContext = DELETE) -> Response:
    row = await _get(ctx, report_id)
    await ctx.session.delete(row)
    await ctx.session.flush()
    await audit.record(ctx.actor, "business.report.deleted", org_id=ctx.org_id, target_type="report", target_id=row.id)
    await ctx.session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
