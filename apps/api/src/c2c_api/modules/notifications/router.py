"""In-app notifications for the signed-in person (Phase 3 step 6, backlog E9-5).

  * GET  /v1/me/notifications                 - newest first, with the unread count.
  * GET  /v1/me/notifications/unread-count    - for the bell in the header.
  * POST /v1/me/notifications/{id}/read       - mark one read.
  * POST /v1/me/notifications/read-all        - mark all read.
  * GET/PUT /v1/me/notification-preferences   - switch kinds on or off in the app.

Row-level security (migration 0010) limits every query to the person's own notifications, and
hides those about organisations they have left (or staff ones after they stop being staff).
Notifications are created by the actions themselves (core/notify.py), never through this API.
"""

import uuid
from datetime import datetime
from typing import Literal, cast

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert

from c2c_api.core.deps import Actor, get_actor
from c2c_api.core.errors import NotFound
from c2c_api.db.models import Notification, NotificationPreference, Organization
from c2c_api.modules.team.names import default_face, default_name

router = APIRouter(prefix="/v1/me", tags=["notifications"])

Kind = Literal[
    "request.created",
    "request.status",
    "deliverable.delivered",
    "member.role",
    "support.granted",
    "support.ended",
    "support.viewed",
    "approval.requested",
    "approval.decided",
    "staff.enquiry",
    "staff.lead_assigned",
]
ORG_KINDS: tuple[Kind, ...] = (
    "request.created",
    "request.status",
    "deliverable.delivered",
    "member.role",
    "support.granted",
    "support.ended",
    "support.viewed",
    "approval.requested",
    "approval.decided",
)
STAFF_KINDS: tuple[Kind, ...] = ("staff.enquiry", "staff.lead_assigned")


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: Kind
    org_id: uuid.UUID | None
    org_name: str | None
    entity_id: uuid.UUID | None
    subject: str | None
    detail: str | None
    agent_name: str | None = None  # the AI employee an approval is about, as this company calls it
    agent_title: str | None = None
    agent_face: str | None = None
    created_at: datetime
    read_at: datetime | None


class NotificationPage(BaseModel):
    unread: int
    total: int
    items: list[NotificationOut]


class UnreadCount(BaseModel):
    unread: int


class MarkedRead(BaseModel):
    updated: int


class Preference(BaseModel):
    kind: Kind
    in_app: bool


class PreferencesIn(BaseModel):
    preferences: list[Preference]


async def _unread(actor: Actor) -> int:
    stmt = select(func.count()).select_from(Notification).where(Notification.read_at.is_(None))
    return int((await actor.session.execute(stmt)).scalar_one())


@router.get("/notifications", response_model=NotificationPage)
async def list_notifications(
    actor: Actor = Depends(get_actor),
    unread_only: bool = False,
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> NotificationPage:
    base = select(Notification)
    if unread_only:
        base = base.where(Notification.read_at.is_(None))
    total = int((await actor.session.execute(select(func.count()).select_from(base.subquery()))).scalar_one())
    rows = (
        await actor.session.execute(
            select(Notification, Organization.name)
            .outerjoin(Organization, Organization.id == Notification.org_id)
            .where(Notification.id.in_(base.with_only_columns(Notification.id).scalar_subquery()))
            .order_by(Notification.created_at.desc(), Notification.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    asked = await actor.session.execute(
        text("SELECT * FROM c2c.notification_agents(CAST(:ids AS uuid[]))"), {"ids": [n.id for n, _ in rows]}
    )
    who = {r.notification_id: r for r in asked}
    items = [
        NotificationOut(
            id=n.id,
            kind=cast(Kind, n.kind),
            org_id=n.org_id,
            org_name=org_name,
            entity_id=n.entity_id,
            subject=n.subject,
            detail=n.detail,
            agent_name=(who[n.id].agent_name or default_name(who[n.id].agent_key, who[n.id].agent_title))
            if n.id in who
            else None,
            agent_title=who[n.id].agent_title if n.id in who else None,
            agent_face=(who[n.id].agent_face or default_face(who[n.id].agent_key)) if n.id in who else None,
            created_at=n.created_at,
            read_at=n.read_at,
        )
        for n, org_name in rows
    ]
    unread = await _unread(actor)
    await actor.session.commit()
    return NotificationPage(unread=unread, total=total, items=items)


@router.get("/notifications/unread-count", response_model=UnreadCount)
async def unread_count(actor: Actor = Depends(get_actor)) -> UnreadCount:
    unread = await _unread(actor)
    await actor.session.commit()
    return UnreadCount(unread=unread)


@router.post("/notifications/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(notification_id: uuid.UUID, actor: Actor = Depends(get_actor)) -> Response:
    found = (
        await actor.session.execute(select(Notification.id).where(Notification.id == notification_id))
    ).scalar_one_or_none()
    if found is None:
        raise NotFound("Notification not found")
    await actor.session.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.read_at.is_(None))
        .values(read_at=func.now())
    )
    await actor.session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/notifications/read-all", response_model=MarkedRead)
async def mark_all_read(actor: Actor = Depends(get_actor)) -> MarkedRead:
    result = await actor.session.execute(
        update(Notification).where(Notification.read_at.is_(None)).values(read_at=func.now())
    )
    await actor.session.commit()
    return MarkedRead(updated=int(getattr(result, "rowcount", 0) or 0))


async def _kinds_for(actor: Actor) -> tuple[Kind, ...]:
    is_staff = bool((await actor.session.execute(text("SELECT c2c.is_staff()"))).scalar())
    return ORG_KINDS + STAFF_KINDS if is_staff else ORG_KINDS


async def _preferences(actor: Actor) -> list[Preference]:
    kinds = await _kinds_for(actor)
    off = set(
        (
            await actor.session.execute(
                select(NotificationPreference.kind).where(NotificationPreference.in_app.is_(False))
            )
        ).scalars()
    )
    return [Preference(kind=k, in_app=k not in off) for k in kinds]


@router.get("/notification-preferences", response_model=list[Preference])
async def get_preferences(actor: Actor = Depends(get_actor)) -> list[Preference]:
    out = await _preferences(actor)
    await actor.session.commit()
    return out


@router.put("/notification-preferences", response_model=list[Preference])
async def set_preferences(body: PreferencesIn, actor: Actor = Depends(get_actor)) -> list[Preference]:
    allowed = set(await _kinds_for(actor))
    for p in body.preferences:
        if p.kind not in allowed:
            continue  # staff kinds are ignored for people who are not staff
        stmt = insert(NotificationPreference).values(user_id=actor.user.id, kind=p.kind, in_app=p.in_app)
        await actor.session.execute(
            stmt.on_conflict_do_update(
                index_elements=[NotificationPreference.user_id, NotificationPreference.kind],
                set_={"in_app": stmt.excluded.in_app, "updated_at": func.now()},
            )
        )
    out = await _preferences(actor)
    await actor.session.commit()
    return out
