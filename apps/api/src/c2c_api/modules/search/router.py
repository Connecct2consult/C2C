"""Global search (Phase 3 step 6, backlog E9-5): GET /v1/search?q=...

Searches only what the person can already open, using the same database rules as the screens:
  * Every organisation they are an active member of whose role can read business records:
    clients (name, email), projects, service requests and deliverables (titles). Each
    organisation is searched under its own organisation context, so row-level security keeps
    results from one organisation out of another.
  * C2C staff with a two-factor session also get, per permission: client organisations (names
    only, platform.orgs.read), sales leads (platform.sales.read) and website enquiries
    (platform.enquiries.read). Staff searches that return leads or enquiries are written to the
    staff activity log (counts only; never the search words).
At most PER_GROUP results per group; `more` says whether the list page has further matches.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import or_, select, text
from sqlalchemy.orm import InstrumentedAttribute

from c2c_api.core import audit
from c2c_api.core.db import set_org_context
from c2c_api.core.deps import Actor, get_actor
from c2c_api.db.models import (
    Client,
    Deliverable,
    Organization,
    OrganizationMember,
    Permission,
    Project,
    RolePermission,
    SalesLead,
    ServiceRequest,
)

router = APIRouter(prefix="/v1", tags=["search"])

PER_GROUP = 5
MAX_ORGS = 20


class Hit(BaseModel):
    id: uuid.UUID
    title: str
    hint: str | None = None


class Group(BaseModel):
    items: list[Hit]
    more: bool


class OrgResults(BaseModel):
    org_id: uuid.UUID
    org_name: str
    clients: Group
    projects: Group
    service_requests: Group
    deliverables: Group


class StaffResults(BaseModel):
    orgs: Group | None = None
    leads: Group | None = None
    enquiries: Group | None = None


class SearchResults(BaseModel):
    q: str
    orgs: list[OrgResults]
    staff: StaffResults | None


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _group(hits: list[Hit]) -> Group:
    return Group(items=hits[:PER_GROUP], more=len(hits) > PER_GROUP)


async def _find(
    actor: Actor,
    model: Any,
    org_id: uuid.UUID,
    columns: list[InstrumentedAttribute[Any]],
    title: InstrumentedAttribute[Any],
    pattern: str,
) -> Group:
    rows = (
        await actor.session.execute(
            select(model.id, title, model.status)
            .where(model.org_id == org_id, or_(*[c.ilike(pattern, escape="\\") for c in columns]))
            .order_by(model.updated_at.desc())
            .limit(PER_GROUP + 1)
        )
    ).all()
    return _group([Hit(id=i, title=t, hint=s) for i, t, s in rows])


async def _org_results(actor: Actor, pattern: str) -> list[OrgResults]:
    orgs = (
        await actor.session.execute(
            select(Organization.id, Organization.name)
            .join(OrganizationMember, OrganizationMember.org_id == Organization.id)
            .join(RolePermission, RolePermission.role_id == OrganizationMember.role_id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(
                OrganizationMember.user_id == actor.user.id,
                OrganizationMember.status == "active",
                Organization.deleted_at.is_(None),
                Permission.key == "business.read",
            )
            .order_by(Organization.name)
            .limit(MAX_ORGS)
        )
    ).all()
    out: list[OrgResults] = []
    for org_id, org_name in orgs:
        await set_org_context(actor.session, org_id)  # row-level security now covers this organisation only
        out.append(
            OrgResults(
                org_id=org_id,
                org_name=org_name,
                clients=await _find(actor, Client, org_id, [Client.name, Client.email], Client.name, pattern),
                projects=await _find(actor, Project, org_id, [Project.name], Project.name, pattern),
                service_requests=await _find(
                    actor, ServiceRequest, org_id, [ServiceRequest.title], ServiceRequest.title, pattern
                ),
                deliverables=await _find(actor, Deliverable, org_id, [Deliverable.title], Deliverable.title, pattern),
            )
        )
    return [o for o in out if any(g.items for g in (o.clients, o.projects, o.service_requests, o.deliverables))]


async def _has(actor: Actor, perm: str) -> bool:
    return bool((await actor.session.execute(text("SELECT c2c.has_platform_permission(:p)"), {"p": perm})).scalar())


async def _staff_results(actor: Actor, q: str, pattern: str) -> StaffResults | None:
    if not actor.user.mfa_verified or not (await actor.session.execute(text("SELECT c2c.is_staff()"))).scalar():
        return None
    needle = q.casefold()
    out = StaffResults()
    if await _has(actor, "platform.orgs.read"):
        org_rows = (await actor.session.execute(text("SELECT * FROM c2c.platform_org_directory()"))).mappings().all()
        hits = [
            Hit(id=r["id"], title=r["name"], hint="deleted" if r["deleted_at"] else None)
            for r in org_rows
            if needle in r["name"].casefold() or needle in r["slug"].casefold()
        ]
        out.orgs = _group(hits)
    if await _has(actor, "platform.sales.read"):
        lead_rows = (
            await actor.session.execute(
                select(SalesLead.id, SalesLead.name, SalesLead.company, SalesLead.stage)
                .where(
                    or_(
                        SalesLead.name.ilike(pattern, escape="\\"),
                        SalesLead.company.ilike(pattern, escape="\\"),
                        SalesLead.email.ilike(pattern, escape="\\"),
                    )
                )
                .order_by(SalesLead.updated_at.desc())
                .limit(PER_GROUP + 1)
            )
        ).all()
        out.leads = _group([Hit(id=i, title=f"{n} ({c})" if c else n, hint=s) for i, n, c, s in lead_rows])
    if await _has(actor, "platform.enquiries.read"):
        enq_rows = (
            (await actor.session.execute(text("SELECT * FROM c2c.platform_website_enquiries(500)"))).mappings().all()
        )
        fields = ("name", "email", "company", "topic")
        hits = [
            Hit(id=r["id"], title=f"{r['name']} ({r['company']})" if r["company"] else r["name"], hint=r["status"])
            for r in enq_rows
            if any(needle in (r[f] or "").casefold() for f in fields)
        ]
        out.enquiries = _group(hits)
    found = {k: len(g.items) for k, g in (("leads", out.leads), ("enquiries", out.enquiries)) if g and g.items}
    if found:
        await audit.record(actor, "platform.search", metadata=found)
    return out


@router.get("/search", response_model=SearchResults)
async def search(
    actor: Actor = Depends(get_actor),
    q: str = Query(..., min_length=2, max_length=100, description="Words to look for"),
) -> SearchResults:
    q = " ".join(q.split())
    pattern = _like(q)
    # Staff first: it runs without an organisation context (set_org_context below changes it).
    staff = await _staff_results(actor, q, pattern)
    orgs = await _org_results(actor, pattern)
    await actor.session.commit()
    return SearchResults(q=q, orgs=orgs, staff=staff)
