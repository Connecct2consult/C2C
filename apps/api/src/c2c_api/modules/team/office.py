"""The live office on the dashboard: what this person's AI team is doing, in one read.

Only the person's own requests (Row Level Security), only the plain facts of each step (see
tasks/timeline.py), and of a colleague's request only that there is one. After this the page follows
each running request on its own live stream.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, exists, or_, select

from c2c_api.ai import orchestrator
from c2c_api.core.deps import OrgContext, require
from c2c_api.db.models import Task, TaskEvent
from c2c_api.modules.approvals.router import ApprovalOut, waiting_for
from c2c_api.modules.tasks import router as tasks
from c2c_api.modules.tasks.timeline import EventFacts, after_of, facts, file_names
from c2c_api.modules.team import names
from c2c_api.modules.team.router import TeamMemberOut, get_team

router = APIRouter(prefix="/v1/orgs/{org_id}/office", tags=["team"])

READ = Depends(require("tasks.read"))
# "Today" depends on where the person is, so the page picks it from the last day and a half.
FINISHED_FOR = timedelta(hours=36)
QUESTION_FOR = timedelta(days=7)
TASK_LIMIT = 30
EVENT_LIMIT = 100  # per request on average


class OfficeTask(BaseModel):
    id: UUID
    title: str
    status: str
    simulated: bool
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    agent: str | None  # the AI employee it was sent to by name
    waits_for: UUID | None  # it starts when this one has ended
    question: str | None  # what the AI team asks, until it is answered
    error: str | None
    events: list[EventFacts]


class OfficeOut(BaseModel):
    now: datetime
    team: list[TeamMemberOut]
    tasks: list[OfficeTask]  # oldest first
    approvals: list[ApprovalOut]  # waiting for this person's decision


@router.get("", response_model=OfficeOut)
async def get_office(ctx: OrgContext = READ) -> OfficeOut:
    s, now = ctx.session, datetime.now(UTC)
    answered = exists().where(TaskEvent.task_id == Task.id, TaskEvent.type == "task.answered")
    rows = list(
        (
            await s.execute(
                select(Task)
                .where(
                    Task.org_id == ctx.org_id,
                    Task.created_by == ctx.actor.user.id,
                    or_(
                        Task.status.in_(("queued", "running")),
                        and_(Task.status.in_(("completed", "failed")), Task.finished_at >= now - FINISHED_FOR),
                        and_(Task.status == "needs_input", Task.finished_at >= now - QUESTION_FOR, ~answered),
                    ),
                )
                .order_by(Task.created_at.desc())
                .limit(TASK_LIMIT)
            )
        ).scalars()
    )[::-1]
    events = list(
        (
            await s.execute(
                select(TaskEvent)
                .where(TaskEvent.task_id.in_([t.id for t in rows]))
                .order_by(TaskEvent.id)
                .limit(TASK_LIMIT * EVENT_LIMIT)
            )
        ).scalars()
    )
    files = await file_names(s, events)
    staff = await names.load(s, ctx.org_id)
    out = []
    for t in rows:
        own = [e for e in events if e.task_id == t.id]
        after = next((after_of(e) for e in own if e.type == "task.waiting"), None)
        out.append(
            OfficeTask(
                id=t.id,
                title=t.title,
                status=t.status,
                simulated=t.simulated,
                created_at=t.created_at,
                started_at=t.started_at,
                finished_at=t.finished_at,
                agent=next((str(e.data["agent"]) for e in own if e.type == "task.addressed"), None),
                waits_for=after if t.status == "queued" else None,
                question=t.result if t.status == "needs_input" else None,
                error=names.in_message(t.error, staff) if t.error else None,
                events=[EventFacts(**facts(e, files)) for e in own],
            )
        )
    office = OfficeOut(now=now, team=await get_team(ctx), tasks=out, approvals=await waiting_for(ctx))
    await _pick_up(ctx, rows, {t.id: t.waits_for for t in out}, now)
    return office


async def _pick_up(ctx: OrgContext, rows: list[Task], waits: dict[UUID, UUID | None], now: datetime) -> None:
    """Goes on with requests a stopped server left behind, as opening the request itself does. Last,
    because it ends this person's database context."""
    ids = [w for w in waits.values() if w]
    open_ = set(
        (await ctx.session.execute(select(Task.id).where(Task.id.in_(ids), Task.status.in_(("queued", "running")))))
        .scalars()
        .all()
    )
    left = []
    for t in rows:
        if t.status != "queued":
            continue
        first = waits[t.id]
        # Running one twice does nothing: only a queued request is started (orchestrator._load).
        if first not in open_ if first else now - t.updated_at > orchestrator.STALE_AFTER:
            left.append(t.id)
    stopped = next((t for t in rows if t.status == "running" and now - t.updated_at > orchestrator.STALE_AFTER), None)
    outcome = await tasks.recover(ctx, stopped) if stopped else "none"
    if stopped and outcome != "none":
        await ctx.session.commit()
        if outcome == "resumed":
            left.append(stopped.id)
    for task_id in left:
        orchestrator.schedule(task_id, ctx.org_id, ctx.actor.user.id)
