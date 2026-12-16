"""Time-limited support access (Phase 3 step 5, backlog E9-9; migration 0009).

Clients' side (/v1/orgs/{org_id}/support): an owner or admin (support.manage) opens access for
C2C support with a reason and a length of time, can end it early, and sees every grant and every
support view of their organisation.

Staff side (/v1/platform/support): staff with platform.support_access and a two-factor session
see which organisations currently allow access and can READ their business records while the
grant lasts. The database enforces the same rule (c2c.has_support_access), so the API cannot
widen it. Every view is written to the organisation's own audit log.
"""

import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import aliased

from c2c_api.core import audit, notify
from c2c_api.core.db import set_org_context
from c2c_api.core.deps import Actor, OrgContext, get_actor, require, require_mfa
from c2c_api.core.errors import Conflict, Forbidden, NotFound
from c2c_api.db.models import Client, Deliverable, Project, ServiceRequest, SupportGrant, User
from c2c_api.modules.business.router import ClientOut, DeliverableOut, ProjectOut, RequestOut

org_router = APIRouter(prefix="/v1/orgs/{org_id}/support", tags=["support"])
staff_router = APIRouter(prefix="/v1/platform/support", tags=["support"])

MANAGE = Depends(require("support.manage"))
Hours = Literal[1, 8, 24, 72, 168]
Kind = Literal["clients", "projects", "service-requests", "deliverables"]


# ---------- schemas ----------
class GrantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Annotated[str, Field(min_length=5, max_length=500)]
    hours: Hours

    @field_validator("reason", mode="before")
    @classmethod
    def _trim(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


class GrantOut(BaseModel):
    id: uuid.UUID
    reason: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    created_by_name: str | None
    revoked_by_name: str | None
    active: bool


class SupportLogEntry(BaseModel):
    id: int
    created_at: datetime
    action: str
    actor: str | None
    kind: str | None = None
    hours: int | None = None


class SupportOverview(BaseModel):
    now: datetime
    grants: list[GrantOut]
    log: list[SupportLogEntry]


class SupportOrg(BaseModel):
    org_id: uuid.UUID
    org_name: str
    grant_id: uuid.UUID
    reason: str
    created_at: datetime
    expires_at: datetime
    granted_by: str | None


class SupportCounts(BaseModel):
    clients: int
    projects: int
    service_requests: int
    deliverables: int


class SupportView(BaseModel):
    org: SupportOrg
    kind: Kind
    counts: SupportCounts
    total: int
    clients: list[ClientOut] = []
    projects: list[ProjectOut] = []
    service_requests: list[RequestOut] = []
    deliverables: list[DeliverableOut] = []


# ---------- clients' side ----------
async def _db_now(session: Any) -> datetime:
    value: datetime = (await session.execute(text("SELECT now()"))).scalar_one()
    return value


async def _grants(ctx: OrgContext, now: datetime, grant_id: uuid.UUID | None = None) -> list[GrantOut]:
    creator, ender = aliased(User), aliased(User)
    stmt = (
        select(SupportGrant, creator.display_name, creator.email, ender.display_name, ender.email)
        .outerjoin(creator, creator.id == SupportGrant.created_by)
        .outerjoin(ender, ender.id == SupportGrant.revoked_by)
        .where(SupportGrant.org_id == ctx.org_id)
        .order_by(SupportGrant.created_at.desc())
        .limit(50)
    )
    if grant_id:
        stmt = stmt.where(SupportGrant.id == grant_id)
    rows = (await ctx.session.execute(stmt)).all()
    return [
        GrantOut(
            id=g.id,
            reason=g.reason,
            created_at=g.created_at,
            expires_at=g.expires_at,
            revoked_at=g.revoked_at,
            created_by_name=cn or ce,
            revoked_by_name=en or ee,
            active=g.revoked_at is None and g.expires_at > now,
        )
        for g, cn, ce, en, ee in rows
    ]


@org_router.get("", response_model=SupportOverview)
async def support_overview(ctx: OrgContext = MANAGE) -> SupportOverview:
    now = await _db_now(ctx.session)
    rows = (
        await ctx.session.execute(text("SELECT * FROM c2c.org_support_log(:o, 100)"), {"o": str(ctx.org_id)})
    ).mappings()
    log = [
        SupportLogEntry(
            id=r["id"],
            created_at=r["created_at"],
            action=r["action"],
            actor=r["actor"],
            kind=(r["metadata"] or {}).get("kind"),
            hours=(r["metadata"] or {}).get("hours"),
        )
        for r in rows
    ]
    return SupportOverview(now=now, grants=await _grants(ctx, now), log=log)


@org_router.post("/grants", response_model=GrantOut, status_code=status.HTTP_201_CREATED)
async def open_support_access(body: GrantIn, ctx: OrgContext = MANAGE) -> GrantOut:
    now = await _db_now(ctx.session)
    grant = SupportGrant(
        id=uuid.uuid4(),
        org_id=ctx.org_id,
        reason=body.reason,
        created_by=ctx.actor.user.id,
        created_at=now,
        expires_at=now + timedelta(hours=body.hours),
    )
    ctx.session.add(grant)
    await ctx.session.flush()
    await audit.record(
        ctx.actor,
        "support.granted",
        org_id=ctx.org_id,
        target_type="support_grant",
        target_id=grant.id,
        metadata={"hours": body.hours},
    )
    await notify.org(
        ctx.session,
        ctx.org_id,
        "support.granted",
        permission="support.manage",
        entity_id=grant.id,
        subject=grant.reason,
    )
    out = (await _grants(ctx, now, grant.id))[0]
    await ctx.session.commit()
    return out


@org_router.post("/grants/{grant_id}/end", response_model=GrantOut)
async def end_support_access(grant_id: uuid.UUID, ctx: OrgContext = MANAGE) -> GrantOut:
    now = await _db_now(ctx.session)
    grant = (
        await ctx.session.execute(
            select(SupportGrant).where(SupportGrant.id == grant_id, SupportGrant.org_id == ctx.org_id)
        )
    ).scalar_one_or_none()
    if grant is None:
        raise NotFound("Support access not found")
    if grant.revoked_at is not None or grant.expires_at <= now:
        raise Conflict("This support access has already ended.", code="support_access_ended")
    grant.revoked_at = now
    grant.revoked_by = ctx.actor.user.id
    await ctx.session.flush()
    await audit.record(ctx.actor, "support.ended", org_id=ctx.org_id, target_type="support_grant", target_id=grant.id)
    await notify.org(
        ctx.session, ctx.org_id, "support.ended", permission="support.manage", entity_id=grant.id, subject=grant.reason
    )
    out = (await _grants(ctx, now, grant.id))[0]
    await ctx.session.commit()
    return out


# ---------- staff side ----------
async def support_staff(actor: Actor = Depends(get_actor)) -> Actor:
    require_mfa(actor)  # every C2C staff tool needs two-factor sign-in (D-27)
    allowed = (
        await actor.session.execute(text("SELECT c2c.has_platform_permission('platform.support_access')"))
    ).scalar()
    if not allowed:
        raise Forbidden("Missing permission: platform.support_access")
    return actor


STAFF = Depends(support_staff)


async def _support_orgs(actor: Actor) -> list[SupportOrg]:
    rows = (await actor.session.execute(text("SELECT * FROM c2c.platform_support_orgs()"))).mappings()
    return [SupportOrg(**r) for r in rows]


@staff_router.get("/orgs", response_model=list[SupportOrg])
async def orgs_allowing_support(actor: Actor = STAFF) -> list[SupportOrg]:
    return await _support_orgs(actor)


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@staff_router.get("/orgs/{org_id}", response_model=SupportView)
async def view_org_records(
    org_id: uuid.UUID,
    kind: Kind = "clients",
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    actor: Actor = STAFF,
) -> SupportView:
    """Read-only. Answers 404 unless the organisation has an active grant right now."""
    grant = next((g for g in await _support_orgs(actor) if g.org_id == org_id), None)
    if grant is None:
        raise NotFound("This organisation has not given support access, or it has ended.", code="no_support_access")
    session = actor.session
    await set_org_context(session, org_id)  # the database's support policies need it

    async def count(model: Any) -> int:
        n: int = (
            await session.execute(select(func.count()).select_from(model).where(model.org_id == org_id))
        ).scalar_one()
        return n

    counts = SupportCounts(
        clients=await count(Client),
        projects=await count(Project),
        service_requests=await count(ServiceRequest),
        deliverables=await count(Deliverable),
    )
    pattern = _like(q.strip()) if q and q.strip() else None
    view = SupportView(org=grant, kind=kind, counts=counts, total=0)

    async def page(stmt: Any, model: Any, search: list[Any]) -> list[Any]:
        stmt = stmt.where(model.org_id == org_id)
        if pattern:
            stmt = stmt.where(or_(*(c.ilike(pattern, escape="\\") for c in search)))
        view.total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        stmt = stmt.order_by(model.created_at.desc(), model.id).limit(limit).offset(offset)
        return list((await session.execute(stmt)).all())

    if kind == "clients":
        rows = await page(select(Client), Client, [Client.name, Client.email])
        view.clients = [ClientOut.model_validate(r[0]) for r in rows]
    elif kind == "projects":
        rows = await page(
            select(Project, Client.name).outerjoin(Client, Client.id == Project.client_id), Project, [Project.name]
        )
        view.projects = [ProjectOut.model_validate(p).model_copy(update={"client_name": n}) for p, n in rows]
    elif kind == "service-requests":
        rows = await page(
            select(ServiceRequest, Project.name).outerjoin(Project, Project.id == ServiceRequest.project_id),
            ServiceRequest,
            [ServiceRequest.title],
        )
        view.service_requests = [RequestOut.model_validate(r).model_copy(update={"project_name": n}) for r, n in rows]
    else:
        rows = await page(
            select(Deliverable, Project.name).outerjoin(Project, Project.id == Deliverable.project_id),
            Deliverable,
            [Deliverable.title],
        )
        view.deliverables = [DeliverableOut.model_validate(d).model_copy(update={"project_name": n}) for d, n in rows]

    # Shown to the organisation's owners and admins on their Support access page.
    await audit.record(
        actor,
        "support.viewed",
        org_id=org_id,
        target_type="organization",
        target_id=org_id,
        metadata={"kind": kind, "grant_id": str(grant.grant_id)},
    )
    # The client's owners and admins hear when support starts looking (once per grant).
    await notify.org(
        session, org_id, "support.viewed", permission="support.manage", entity_id=grant.grant_id, detail=kind
    )
    await session.commit()
    return view
