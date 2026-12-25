"""Business records of an organisation: clients, projects, service requests, deliverables
(Phase 3, backlog E9-6).

Every route runs inside the caller's verified organisation (get_org_context) and checks a
permission key; the database checks both again with Row Level Security (migration 0007).
Audit entries carry record ids only, never names or contact details.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import InstrumentedAttribute

from c2c_api.core import audit, notify
from c2c_api.core.deps import OrgContext, require
from c2c_api.core.errors import AppError, Conflict, NotFound
from c2c_api.db.models import Client, Deliverable, Project, ServiceRequest

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["business"])

READ = Depends(require("business.read"))
WRITE = Depends(require("business.write"))
DELETE = Depends(require("business.delete"))

ClientStatus = Literal["lead", "active", "inactive"]
ProjectStatus = Literal["planned", "active", "on_hold", "completed", "cancelled"]
RequestStatus = Literal["submitted", "in_review", "in_progress", "completed", "closed"]
RequestCategory = Literal["advisory", "ai", "solutions", "other"]
RequestPriority = Literal["low", "normal", "high", "urgent"]
DeliverableStatus = Literal["not_started", "in_progress", "delivered", "accepted"]

Name = Annotated[str, Field(min_length=2, max_length=200)]
LongText = Annotated[str, Field(max_length=4000)]
Phone = Annotated[str, Field(max_length=40)]

SearchQ = Annotated[str | None, Query(max_length=100, description="Words to look for (name, title, email)")]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0, le=100_000)]


# ---------- schemas ----------
class _In(BaseModel):
    """Trims text; an empty optional field means 'no value'."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def _tidy(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v


class ClientIn(_In):
    name: Name
    email: EmailStr | None = None
    phone: Phone | None = None
    status: ClientStatus = "active"
    notes: LongText | None = None


class ClientPatch(_In):
    name: Name | None = None
    email: EmailStr | None = None
    phone: Phone | None = None
    status: ClientStatus | None = None
    notes: LongText | None = None


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    status: ClientStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ProjectIn(_In):
    name: Name
    client_id: uuid.UUID | None = None
    status: ProjectStatus = "planned"
    start_date: date | None = None
    due_date: date | None = None
    description: LongText | None = None


class ProjectPatch(_In):
    name: Name | None = None
    client_id: uuid.UUID | None = None
    status: ProjectStatus | None = None
    start_date: date | None = None
    due_date: date | None = None
    description: LongText | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    client_id: uuid.UUID | None
    client_name: str | None = None
    status: ProjectStatus
    start_date: date | None
    due_date: date | None
    description: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None  # when it was finished; empty if not, or finished before 0034


class RequestIn(_In):
    title: Name
    description: LongText | None = None
    category: RequestCategory = "other"
    priority: RequestPriority = "normal"
    status: RequestStatus = "submitted"
    project_id: uuid.UUID | None = None


class RequestPatch(_In):
    title: Name | None = None
    description: LongText | None = None
    category: RequestCategory | None = None
    priority: RequestPriority | None = None
    status: RequestStatus | None = None
    project_id: uuid.UUID | None = None


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    description: str | None
    category: RequestCategory
    priority: RequestPriority
    status: RequestStatus
    project_id: uuid.UUID | None
    project_name: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None  # when it was finished; empty if not, or finished before 0034


class DeliverableIn(_In):
    title: Name
    project_id: uuid.UUID
    status: DeliverableStatus = "not_started"
    due_date: date | None = None
    description: LongText | None = None


class DeliverablePatch(_In):
    title: Name | None = None
    project_id: uuid.UUID | None = None
    status: DeliverableStatus | None = None
    due_date: date | None = None
    description: LongText | None = None


class DeliverableOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    project_id: uuid.UUID
    project_name: str | None = None
    status: DeliverableStatus
    due_date: date | None
    description: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None  # when it was finished; empty if not, or finished before 0034


class ClientPage(BaseModel):
    items: list[ClientOut]
    total: int


class ProjectPage(BaseModel):
    items: list[ProjectOut]
    total: int


class RequestPage(BaseModel):
    items: list[RequestOut]
    total: int


class DeliverablePage(BaseModel):
    items: list[DeliverableOut]
    total: int


class BusinessSummary(BaseModel):
    """Record counts by status: the real numbers behind the dashboards (no estimates)."""

    clients: dict[str, int]
    projects: dict[str, int]
    service_requests: dict[str, int]
    deliverables: dict[str, int]


class DueItem(BaseModel):
    """An unfinished project or deliverable with a due date (overdue, or due within the window)."""

    kind: Literal["project", "deliverable"]
    id: uuid.UUID
    title: str
    status: str
    due_date: date
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    client_name: str | None = None


class BusinessDashboard(BaseModel):
    today: date
    due_window_days: int
    summary: BusinessSummary
    due: list[DueItem]
    open_requests: list[RequestOut]


# ---------- helpers ----------
Model = type[Client] | type[Project] | type[ServiceRequest] | type[Deliverable]
Row = Client | Project | ServiceRequest | Deliverable


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


async def _page[*Ts](
    ctx: OrgContext,
    stmt: Select[*Ts],
    model: Model,
    search: list[InstrumentedAttribute[Any]],
    q: str | None,
    limit: int,
    offset: int,
) -> tuple[list[Any], int]:
    stmt = stmt.where(model.org_id == ctx.org_id)
    if q and q.strip():
        pattern = _like(q.strip())
        stmt = stmt.where(or_(*(col.ilike(pattern, escape="\\") for col in search)))
    total = (await ctx.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    ordered = stmt.order_by(model.created_at.desc(), model.id).limit(limit).offset(offset)
    rows = (await ctx.session.execute(ordered)).all()
    return list(rows), total


async def _get(ctx: OrgContext, model: Model, record_id: uuid.UUID, what: str) -> Any:
    row = (
        await ctx.session.execute(select(model).where(model.id == record_id, model.org_id == ctx.org_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFound(f"{what} not found")
    return row


async def _check_link(ctx: OrgContext, model: Model, record_id: uuid.UUID | None, field: str, what: str) -> None:
    """A link must point at a record of the same organisation that the caller can see."""
    if record_id is None:
        return
    found = (
        await ctx.session.execute(select(model.id).where(model.id == record_id, model.org_id == ctx.org_id))
    ).scalar_one_or_none()
    if found is None:
        raise AppError(f"{what} not found in this organisation", code=f"invalid_{field}")


def _patch_fields(body: _In, required: set[str]) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    for field in required & data.keys():
        if data[field] is None:
            raise AppError(f"{field} cannot be empty", code="validation_error")
    return data


def _check_dates(start: date | None, due: date | None) -> None:
    if start and due and due < start:
        raise AppError("The due date cannot be before the start date", code="invalid_dates")


async def _save(ctx: OrgContext, row: Row, action: str, kind: str, *, notice: dict[str, Any] | None = None) -> None:
    """`notice`: an in-app notification to send with the change (notify.org keyword arguments)."""
    await ctx.session.flush()
    await ctx.session.refresh(row)
    await audit.record(ctx.actor, f"business.{kind}.{action}", org_id=ctx.org_id, target_type=kind, target_id=row.id)
    if notice:
        await notify.org(ctx.session, ctx.org_id, entity_id=row.id, permission="business.read", **notice)
    await ctx.session.commit()


async def _remove(ctx: OrgContext, row: Row, kind: str, conflict: str | None = None) -> Response:
    await ctx.session.delete(row)
    try:
        await ctx.session.flush()
    except IntegrityError as exc:
        raise Conflict(conflict or "This record is still in use") from exc
    await audit.record(ctx.actor, f"business.{kind}.deleted", org_id=ctx.org_id, target_type=kind, target_id=row.id)
    await ctx.session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- clients ----------
@router.get("/clients", response_model=ClientPage)
async def list_clients(
    q: SearchQ = None,
    status_: Annotated[ClientStatus | None, Query(alias="status")] = None,
    limit: Limit = 50,
    offset: Offset = 0,
    ctx: OrgContext = READ,
) -> ClientPage:
    stmt = select(Client)
    if status_:
        stmt = stmt.where(Client.status == status_)
    rows, total = await _page(ctx, stmt, Client, [Client.name, Client.email], q, limit, offset)
    return ClientPage(items=[ClientOut.model_validate(r[0]) for r in rows], total=total)


@router.post("/clients", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
async def create_client(body: ClientIn, ctx: OrgContext = WRITE) -> ClientOut:
    row = Client(org_id=ctx.org_id, created_by=ctx.actor.user.id, **body.model_dump())
    ctx.session.add(row)
    await _save(ctx, row, "created", "client")
    return ClientOut.model_validate(row)


@router.get("/clients/{client_id}", response_model=ClientOut)
async def get_client(client_id: uuid.UUID, ctx: OrgContext = READ) -> ClientOut:
    return ClientOut.model_validate(await _get(ctx, Client, client_id, "Client"))


@router.patch("/clients/{client_id}", response_model=ClientOut)
async def update_client(client_id: uuid.UUID, body: ClientPatch, ctx: OrgContext = WRITE) -> ClientOut:
    row = await _get(ctx, Client, client_id, "Client")
    for k, v in _patch_fields(body, {"name", "status"}).items():
        setattr(row, k, v)
    await _save(ctx, row, "updated", "client")
    return ClientOut.model_validate(row)


@router.delete("/clients/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_client(client_id: uuid.UUID, ctx: OrgContext = DELETE) -> Response:
    """Its projects are kept, no longer linked to a client."""
    return await _remove(ctx, await _get(ctx, Client, client_id, "Client"), "client")


# ---------- projects ----------
def _project_out(project: Project, client_name: str | None) -> ProjectOut:
    out = ProjectOut.model_validate(project)
    out.client_name = client_name
    return out


async def _client_name(ctx: OrgContext, client_id: uuid.UUID | None) -> str | None:
    if client_id is None:
        return None
    return (
        await ctx.session.execute(select(Client.name).where(Client.id == client_id, Client.org_id == ctx.org_id))
    ).scalar_one_or_none()


@router.get("/projects", response_model=ProjectPage)
async def list_projects(
    q: SearchQ = None,
    status_: Annotated[ProjectStatus | None, Query(alias="status")] = None,
    client_id: uuid.UUID | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
    ctx: OrgContext = READ,
) -> ProjectPage:
    stmt = select(Project, Client.name).outerjoin(
        Client, (Client.id == Project.client_id) & (Client.org_id == Project.org_id)
    )
    if status_:
        stmt = stmt.where(Project.status == status_)
    if client_id:
        stmt = stmt.where(Project.client_id == client_id)
    rows, total = await _page(ctx, stmt, Project, [Project.name], q, limit, offset)
    return ProjectPage(items=[_project_out(p, n) for p, n in rows], total=total)


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(body: ProjectIn, ctx: OrgContext = WRITE) -> ProjectOut:
    _check_dates(body.start_date, body.due_date)
    await _check_link(ctx, Client, body.client_id, "client_id", "Client")
    row = Project(org_id=ctx.org_id, created_by=ctx.actor.user.id, **body.model_dump())
    ctx.session.add(row)
    name = await _client_name(ctx, row.client_id)  # before the commit ends the organisation context
    await _save(ctx, row, "created", "project")
    return _project_out(row, name)


@router.get("/projects/{project_id}", response_model=ProjectOut)
async def get_project(project_id: uuid.UUID, ctx: OrgContext = READ) -> ProjectOut:
    row = await _get(ctx, Project, project_id, "Project")
    return _project_out(row, await _client_name(ctx, row.client_id))


@router.patch("/projects/{project_id}", response_model=ProjectOut)
async def update_project(project_id: uuid.UUID, body: ProjectPatch, ctx: OrgContext = WRITE) -> ProjectOut:
    row = await _get(ctx, Project, project_id, "Project")
    data = _patch_fields(body, {"name", "status"})
    _check_dates(data.get("start_date", row.start_date), data.get("due_date", row.due_date))
    if "client_id" in data:
        await _check_link(ctx, Client, data["client_id"], "client_id", "Client")
    for k, v in data.items():
        setattr(row, k, v)
    name = await _client_name(ctx, row.client_id)
    await _save(ctx, row, "updated", "project")
    return _project_out(row, name)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: uuid.UUID, ctx: OrgContext = DELETE) -> Response:
    """Refused while the project has deliverables; its service requests are kept, unlinked."""
    row = await _get(ctx, Project, project_id, "Project")
    return await _remove(ctx, row, "project", "Delete or move this project's deliverables first")


# ---------- service requests ----------
async def _project_name(ctx: OrgContext, project_id: uuid.UUID | None) -> str | None:
    if project_id is None:
        return None
    return (
        await ctx.session.execute(select(Project.name).where(Project.id == project_id, Project.org_id == ctx.org_id))
    ).scalar_one_or_none()


def _request_out(r: ServiceRequest, project_name: str | None) -> RequestOut:
    out = RequestOut.model_validate(r)
    out.project_name = project_name
    return out


@router.get("/service-requests", response_model=RequestPage)
async def list_service_requests(
    q: SearchQ = None,
    status_: Annotated[RequestStatus | None, Query(alias="status")] = None,
    priority: RequestPriority | None = None,
    category: RequestCategory | None = None,
    project_id: uuid.UUID | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
    ctx: OrgContext = READ,
) -> RequestPage:
    stmt = select(ServiceRequest, Project.name).outerjoin(
        Project, (Project.id == ServiceRequest.project_id) & (Project.org_id == ServiceRequest.org_id)
    )
    if status_:
        stmt = stmt.where(ServiceRequest.status == status_)
    if priority:
        stmt = stmt.where(ServiceRequest.priority == priority)
    if category:
        stmt = stmt.where(ServiceRequest.category == category)
    if project_id:
        stmt = stmt.where(ServiceRequest.project_id == project_id)
    rows, total = await _page(ctx, stmt, ServiceRequest, [ServiceRequest.title], q, limit, offset)
    return RequestPage(items=[_request_out(r, n) for r, n in rows], total=total)


@router.post("/service-requests", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
async def create_service_request(body: RequestIn, ctx: OrgContext = WRITE) -> RequestOut:
    await _check_link(ctx, Project, body.project_id, "project_id", "Project")
    row = ServiceRequest(org_id=ctx.org_id, created_by=ctx.actor.user.id, **body.model_dump())
    ctx.session.add(row)
    name = await _project_name(ctx, row.project_id)
    await _save(ctx, row, "created", "service_request", notice={"kind": "request.created", "subject": row.title})
    return _request_out(row, name)


@router.get("/service-requests/{request_id}", response_model=RequestOut)
async def get_service_request(request_id: uuid.UUID, ctx: OrgContext = READ) -> RequestOut:
    row = await _get(ctx, ServiceRequest, request_id, "Service request")
    return _request_out(row, await _project_name(ctx, row.project_id))


@router.patch("/service-requests/{request_id}", response_model=RequestOut)
async def update_service_request(request_id: uuid.UUID, body: RequestPatch, ctx: OrgContext = WRITE) -> RequestOut:
    row = await _get(ctx, ServiceRequest, request_id, "Service request")
    data = _patch_fields(body, {"title", "category", "priority", "status"})
    if "project_id" in data:
        await _check_link(ctx, Project, data["project_id"], "project_id", "Project")
    old_status = row.status
    for k, v in data.items():
        setattr(row, k, v)
    name = await _project_name(ctx, row.project_id)
    notice = None
    if row.status != old_status and row.created_by is not None:  # tell the person who submitted it
        notice = {"kind": "request.status", "subject": row.title, "detail": row.status, "only_user": row.created_by}
    await _save(ctx, row, "updated", "service_request", notice=notice)
    return _request_out(row, name)


@router.delete("/service-requests/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service_request(request_id: uuid.UUID, ctx: OrgContext = DELETE) -> Response:
    return await _remove(ctx, await _get(ctx, ServiceRequest, request_id, "Service request"), "service_request")


# ---------- deliverables ----------
def _deliverable_out(d: Deliverable, project_name: str | None) -> DeliverableOut:
    out = DeliverableOut.model_validate(d)
    out.project_name = project_name
    return out


@router.get("/deliverables", response_model=DeliverablePage)
async def list_deliverables(
    q: SearchQ = None,
    status_: Annotated[DeliverableStatus | None, Query(alias="status")] = None,
    project_id: uuid.UUID | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
    ctx: OrgContext = READ,
) -> DeliverablePage:
    stmt = select(Deliverable, Project.name).outerjoin(
        Project, (Project.id == Deliverable.project_id) & (Project.org_id == Deliverable.org_id)
    )
    if status_:
        stmt = stmt.where(Deliverable.status == status_)
    if project_id:
        stmt = stmt.where(Deliverable.project_id == project_id)
    rows, total = await _page(ctx, stmt, Deliverable, [Deliverable.title], q, limit, offset)
    return DeliverablePage(items=[_deliverable_out(d, n) for d, n in rows], total=total)


@router.post("/deliverables", response_model=DeliverableOut, status_code=status.HTTP_201_CREATED)
async def create_deliverable(body: DeliverableIn, ctx: OrgContext = WRITE) -> DeliverableOut:
    await _check_link(ctx, Project, body.project_id, "project_id", "Project")
    row = Deliverable(org_id=ctx.org_id, created_by=ctx.actor.user.id, **body.model_dump())
    ctx.session.add(row)
    name = await _project_name(ctx, row.project_id)
    delivered = {"kind": "deliverable.delivered", "subject": row.title} if row.status == "delivered" else None
    await _save(ctx, row, "created", "deliverable", notice=delivered)
    return _deliverable_out(row, name)


@router.get("/deliverables/{deliverable_id}", response_model=DeliverableOut)
async def get_deliverable(deliverable_id: uuid.UUID, ctx: OrgContext = READ) -> DeliverableOut:
    row = await _get(ctx, Deliverable, deliverable_id, "Deliverable")
    return _deliverable_out(row, await _project_name(ctx, row.project_id))


@router.patch("/deliverables/{deliverable_id}", response_model=DeliverableOut)
async def update_deliverable(
    deliverable_id: uuid.UUID, body: DeliverablePatch, ctx: OrgContext = WRITE
) -> DeliverableOut:
    row = await _get(ctx, Deliverable, deliverable_id, "Deliverable")
    data = _patch_fields(body, {"title", "project_id", "status"})
    if "project_id" in data:
        await _check_link(ctx, Project, data["project_id"], "project_id", "Project")
    old_status = row.status
    for k, v in data.items():
        setattr(row, k, v)
    name = await _project_name(ctx, row.project_id)
    newly_delivered = row.status == "delivered" and old_status != "delivered"
    notice = {"kind": "deliverable.delivered", "subject": row.title} if newly_delivered else None
    await _save(ctx, row, "updated", "deliverable", notice=notice)
    return _deliverable_out(row, name)


@router.delete("/deliverables/{deliverable_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_deliverable(deliverable_id: uuid.UUID, ctx: OrgContext = DELETE) -> Response:
    return await _remove(ctx, await _get(ctx, Deliverable, deliverable_id, "Deliverable"), "deliverable")


# ---------- summary and dashboard ----------
OPEN_PROJECT = ("planned", "active", "on_hold")
OPEN_REQUEST = ("submitted", "in_review", "in_progress")
OPEN_DELIVERABLE = ("not_started", "in_progress")
DUE_WINDOW_DAYS = 14
DUE_LIMIT = 10
REQUEST_LIMIT = 5


async def _summary(ctx: OrgContext) -> BusinessSummary:
    async def by_status(model: Model) -> dict[str, int]:
        rows = await ctx.session.execute(
            select(model.status, func.count()).where(model.org_id == ctx.org_id).group_by(model.status)
        )
        return {s: n for s, n in rows.all()}

    return BusinessSummary(
        clients=await by_status(Client),
        projects=await by_status(Project),
        service_requests=await by_status(ServiceRequest),
        deliverables=await by_status(Deliverable),
    )


@router.get("/business/summary", response_model=BusinessSummary)
async def business_summary(ctx: OrgContext = READ) -> BusinessSummary:
    return await _summary(ctx)


@router.get("/business/dashboard", response_model=BusinessDashboard)
async def business_dashboard(ctx: OrgContext = READ) -> BusinessDashboard:
    """Everything the company overview shows, from the organisation's own records only:
    counts by status, unfinished work that is overdue or due within 14 days (UTC dates),
    and the most recently changed open service requests."""
    today = datetime.now(UTC).date()
    horizon = today + timedelta(days=DUE_WINDOW_DAYS)

    projects = await ctx.session.execute(
        select(Project, Client.name)
        .outerjoin(Client, (Client.id == Project.client_id) & (Client.org_id == Project.org_id))
        .where(
            Project.org_id == ctx.org_id,
            Project.status.in_(OPEN_PROJECT),
            Project.due_date.is_not(None),
            Project.due_date <= horizon,
        )
        .order_by(Project.due_date, Project.name)
        .limit(DUE_LIMIT)
    )
    deliverables = await ctx.session.execute(
        select(Deliverable, Project.name)
        .join(Project, (Project.id == Deliverable.project_id) & (Project.org_id == Deliverable.org_id))
        .where(
            Deliverable.org_id == ctx.org_id,
            Deliverable.status.in_(OPEN_DELIVERABLE),
            Deliverable.due_date.is_not(None),
            Deliverable.due_date <= horizon,
        )
        .order_by(Deliverable.due_date, Deliverable.title)
        .limit(DUE_LIMIT)
    )
    # cast(): the queries above keep only rows whose due date is set.
    due = [
        DueItem(kind="project", id=p.id, title=p.name, status=p.status, due_date=cast(date, p.due_date), client_name=c)
        for p, c in projects.all()
    ] + [
        DueItem(
            kind="deliverable",
            id=d.id,
            title=d.title,
            status=d.status,
            due_date=cast(date, d.due_date),  # the query keeps only dated rows
            project_id=d.project_id,
            project_name=n,
        )
        for d, n in deliverables.all()
    ]
    due.sort(key=lambda i: (i.due_date, i.title.lower()))

    requests = await ctx.session.execute(
        select(ServiceRequest, Project.name)
        .outerjoin(Project, (Project.id == ServiceRequest.project_id) & (Project.org_id == ServiceRequest.org_id))
        .where(ServiceRequest.org_id == ctx.org_id, ServiceRequest.status.in_(OPEN_REQUEST))
        .order_by(ServiceRequest.updated_at.desc(), ServiceRequest.id)
        .limit(REQUEST_LIMIT)
    )
    return BusinessDashboard(
        today=today,
        due_window_days=DUE_WINDOW_DAYS,
        summary=await _summary(ctx),
        due=due[:DUE_LIMIT],
        open_requests=[_request_out(r, n) for r, n in requests.all()],
    )
