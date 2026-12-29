"""AI tasks of an organisation (Phase 4 step 2, backlog E2-4, E2-6).

POST creates a task and starts it in the background (202); the page then reads its status, steps
and timeline. A task is visible only to the person who created it (Row Level Security, 0012).
The request text goes to the AI provider configured in D-09 (Cloudflare Workers AI) and is never
written to logs or the audit trail.
"""

import asyncio
import json
import re
import time
import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.exc import DBAPIError

from c2c_api.ai import credits, orchestrator
from c2c_api.ai.tools import conversation, found_sources, source_label
from c2c_api.core import audit, ratelimit
from c2c_api.core.deps import OrgContext, require
from c2c_api.core.errors import Conflict, Forbidden, NotFound
from c2c_api.db.models import Agent, AgentMemory, CreditTransaction, Task, TaskEvent, TaskStep, UsageRecord
from c2c_api.modules.billing.features import require_feature
from c2c_api.modules.tasks import attachments, export
from c2c_api.modules.tasks.timeline import EventOut, event_out, file_names
from c2c_api.modules.team import names

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["tasks"])

READ = Depends(require("tasks.read"))
BILLING = Depends(require("billing.read"))
CREATE = Depends(require("tasks.create"))
LIST_LIMIT = 50
# Files a request may carry for the AI team (E6-2, migration 0041); the AI is given their text.
MAX_ATTACHMENTS = 5
ATTACHMENT_GONE = "One of the attached files is not in Files, or you may not see it."
# Ledger entries that change what the company owns (reserve and release only set credits aside).
BALANCE_KINDS = ("grant", "adjust", "commit", "expire")
EVENT_LIMIT = 200
SOURCES_LIMIT = 20
FINISHED = ("completed", "failed", "needs_input")
# Live progress: how often the stream looks for new events, how often it sends a keep-alive line,
# and how long one connection stays open (the browser reconnects after that if still running).
# Every 3 seconds, not every second: each look is 4 database statements per open tab, and an AI
# step takes several seconds anyway, so the slower pace is hardly visible.
STREAM_POLL_SECONDS = 3.0
STREAM_PING_SECONDS = 15.0
STREAM_MAX_SECONDS = 300.0


class TaskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: Annotated[str, Field(min_length=5, max_length=4000)]
    # A follow-up: the earlier, finished request of yours it continues (E6-2).
    follows_task_id: uuid.UUID | None = None
    # Company files to give the AI team (E6-2): ones this person may see, with their text read.
    attachment_ids: Annotated[list[uuid.UUID], Field(max_length=MAX_ATTACHMENTS)] = []
    # The AI employee it is for, chosen by the person. While that one still works on an earlier
    # request of theirs, this one waits and starts next.
    agent_key: Annotated[str, Field(pattern=r"^[a-z_]{2,40}$")] | None = None
    # The request whose question this answers.
    answers_task_id: uuid.UUID | None = None

    @field_validator("attachment_ids")
    @classmethod
    def _once_each(cls, v: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(v)) != len(v):
            raise ValueError("each file can be attached once")
        return v

    @field_validator("request", mode="before")
    @classmethod
    def _trim(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


class TaskSummaryOut(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    simulated: bool
    created_at: datetime
    finished_at: datetime | None
    follows_task_id: uuid.UUID | None = None


class StepOut(BaseModel):
    position: int
    kind: str
    agent_key: str
    prompt_version: int | None = None  # which version of the AI employee's instructions (E4-4)
    status: str
    instruction: str | None
    output: str | None
    model: str | None
    input_tokens: int
    output_tokens: int
    units: float
    tool_calls: int
    attempts: int
    error: str | None


class SourceOut(BaseModel):
    """A passage from the company's files that the AI read for this task (E7-6)."""

    document_id: uuid.UUID
    name: str
    label: str
    cited: bool  # the answer names it, as [name, label]


class AttachmentOut(BaseModel):
    """A company file attached to the request (E6-2); only while this person may see it."""

    document_id: uuid.UUID
    name: str
    kind: str


class TaskOut(TaskSummaryOut):
    request: str
    result: str | None
    error: str | None
    # Why it failed (migration 0016) and whether trying again can help (E4-3).
    failure_kind: str | None = None
    can_retry: bool = False
    input_tokens: int
    output_tokens: int
    units: float
    credits: float
    attempts: int
    started_at: datetime | None
    steps: list[StepOut]
    events: list[EventOut]
    sources: list[SourceOut] = []
    attachments: list[AttachmentOut] = []
    # The AI team was given only part of the attached files' text (E6-2), on its latest run.
    attachments_cut: bool = False
    # The conversation: earlier requests it follows (oldest first) and the follow-ups made on it.
    earlier: list[TaskSummaryOut] = []
    follow_ups: list[TaskSummaryOut] = []


class AgentOut(BaseModel):
    key: str
    name: str  # what this company calls it
    title: str  # its job title, e.g. "Finance AI"
    face: str
    description: str
    kind: str


def _title(request: str) -> str:
    line = re.sub(r"\s+", " ", request).strip()
    return line if len(line) <= 80 else line[:77].rstrip() + "..."


def _summary(t: Task) -> TaskSummaryOut:
    return TaskSummaryOut(
        id=t.id,
        title=t.title,
        status=t.status,
        simulated=t.simulated,
        created_at=t.created_at,
        finished_at=t.finished_at,
        follows_task_id=t.follows_task_id,
    )


async def _thread(ctx: OrgContext, t: Task) -> tuple[list[TaskSummaryOut], list[TaskSummaryOut]]:
    """The earlier requests this one follows (oldest first, at most CONVERSATION_TURNS) and its
    own follow-ups. Row-level security keeps both to this person's requests."""
    earlier: list[TaskSummaryOut] = []
    parent_id = t.follows_task_id
    while parent_id and len(earlier) < orchestrator.CONVERSATION_TURNS:
        parent = (await ctx.session.execute(select(Task).where(Task.id == parent_id))).scalar_one_or_none()
        if parent is None:
            break
        earlier.insert(0, _summary(parent))
        parent_id = parent.follows_task_id
    rows = await ctx.session.execute(
        select(Task).where(Task.follows_task_id == t.id).order_by(Task.created_at).limit(LIST_LIMIT)
    )
    return earlier, [_summary(r) for r in rows.scalars()]


async def _get(ctx: OrgContext, task_id: uuid.UUID) -> Task:
    task = (
        await ctx.session.execute(select(Task).where(Task.id == task_id, Task.org_id == ctx.org_id))
    ).scalar_one_or_none()
    if task is None:
        raise NotFound("Task not found")
    return task


async def _sources(ctx: OrgContext, t: Task) -> list[SourceOut]:
    """Files the AI was given for this task, only those this person may see now: a file deleted or
    made managers-only since then is left out entirely. From the earlier requests of the same
    conversation, only those this answer cites. The answer's own text is not changed."""
    answer = t.result or ""
    own = await found_sources(ctx.session, t.id)
    seen = {(d, label) for d, _, label in own}
    earlier = await conversation(ctx.session, t.id, orchestrator.CONVERSATION_TURNS)
    out = [
        SourceOut(document_id=doc, name=name, label=label, cited=f"[{source_label(name, label)}]" in answer)
        for doc, name, label in own
    ]
    out += [
        SourceOut(document_id=doc, name=name, label=label, cited=True)
        for doc, name, label in await found_sources(ctx.session, earlier[1:])
        if (doc, label) not in seen and f"[{source_label(name, label)}]" in answer
    ]
    return sorted(out, key=lambda s: (not s.cited, s.name, s.label))[:SOURCES_LIMIT]


async def _attachments(ctx: OrgContext, task_id: uuid.UUID) -> list[AttachmentOut]:
    """Row Level Security leaves out a file this person may no longer see (and a deleted file's
    attachment is gone with it)."""
    rows = await ctx.session.execute(
        text(
            "SELECT d.id, d.name, d.kind FROM c2c.task_attachments a JOIN c2c.knowledge_documents d"
            " ON d.id = a.document_id WHERE a.task_id = :t ORDER BY a.position"
        ),
        {"t": task_id},
    )
    return [AttachmentOut(document_id=r.id, name=r.name, kind=r.kind) for r in rows]


async def _check_attachments(ctx: OrgContext, ids: list[uuid.UUID]) -> None:
    """Every file must be one this person may see now, with text C2C could read."""
    if not ids:
        return
    rows = {
        r.id: r
        for r in await ctx.session.execute(
            text(
                "SELECT id, name, text_status FROM c2c.knowledge_documents"
                " WHERE org_id = :o AND id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"o": ctx.org_id, "ids": [str(i) for i in ids]},
        )
    }
    if len(rows) != len(ids):
        raise NotFound(ATTACHMENT_GONE, code="attachment_not_found")
    for r in rows.values():
        if r.text_status != "ready":
            raise Conflict(
                f"C2C could not read any text in {r.name}, so the AI team cannot use it. Remove it from the request.",
                code="attachment_no_text",
            )


async def _out(ctx: OrgContext, t: Task) -> TaskOut:
    steps = (
        await ctx.session.execute(select(TaskStep).where(TaskStep.task_id == t.id).order_by(TaskStep.position))
    ).scalars()
    newest = select(TaskEvent).where(TaskEvent.task_id == t.id).order_by(TaskEvent.id.desc()).limit(EVENT_LIMIT)
    events = list((await ctx.session.execute(newest)).scalars())[::-1]
    files = await file_names(ctx.session, events)
    earlier, follow_ups = await _thread(ctx, t)
    staff = await names.load(ctx.session, ctx.org_id)
    return TaskOut(
        **_summary(t).model_dump(),
        earlier=earlier,
        follow_ups=follow_ups,
        request=t.request,
        result=names.in_answer(t.result, staff) if t.result else t.result,
        error=names.in_message(t.error, staff) if t.error else t.error,
        failure_kind=t.failure_kind,
        can_retry=t.status == "failed" and (t.failure_kind or "internal") in orchestrator.RETRYABLE,
        input_tokens=t.input_tokens,
        output_tokens=t.output_tokens,
        units=float(t.units),
        credits=float(t.credits),
        attempts=t.attempts,
        started_at=t.started_at,
        steps=[
            StepOut(
                position=s.position,
                kind=s.kind,
                agent_key=s.agent_key,
                prompt_version=s.prompt_version,
                status=s.status,
                instruction=s.instruction,
                output=s.output,
                model=s.model,
                input_tokens=s.input_tokens,
                output_tokens=s.output_tokens,
                units=float(s.units),
                tool_calls=s.tool_calls,
                attempts=s.attempts,
                error=s.error,
            )
            for s in steps
        ],
        events=[event_out(e, staff, files) for e in events],
        sources=await _sources(ctx, t),
        attachments=await _attachments(ctx, t.id),
        attachments_cut=bool(
            await ctx.session.scalar(
                select(TaskEvent.data["cut"].as_boolean())
                .where(TaskEvent.task_id == t.id, TaskEvent.type == attachments.READ)
                .order_by(TaskEvent.id.desc())
                .limit(1)
            )
        ),
    )


@router.get("/agents", response_model=list[AgentOut])
async def list_agents(ctx: OrgContext = READ) -> list[AgentOut]:
    """The AI employees available to this organisation."""
    staff = await names.load(ctx.session, ctx.org_id)
    return [
        AgentOut(key=e.key, name=e.name, title=e.title, face=e.face, description=e.description, kind=e.kind)
        for e in staff.values()
        if e.active
    ]


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_202_ACCEPTED)
async def create_task(body: TaskIn, ctx: OrgContext = CREATE) -> TaskOut:
    await ratelimit.check(ratelimit.AI_TASK_CREATE, str(ctx.actor.user.id))
    await require_feature(ctx, "ai_requests")
    if body.follows_task_id is not None:
        earlier = await _get(ctx, body.follows_task_id)  # only your own requests are visible (RLS)
        if earlier.status != "completed":
            raise Conflict("Only a finished request can be followed up. Wait for its answer first.")
    agent_key = await _addressee(ctx, body)
    await _check_attachments(ctx, body.attachment_ids)
    # Locked until this request is saved, so that work cannot end unseen in between.
    busy_with = await _busy_with(ctx, agent_key) if agent_key else None
    task = Task(
        id=uuid.uuid4(),
        org_id=ctx.org_id,
        created_by=ctx.actor.user.id,
        title=_title(body.request),
        request=body.request,
        status="queued",
        follows_task_id=body.follows_task_id,
    )
    ctx.session.add(task)
    await ctx.session.flush()
    try:
        for position, document_id in enumerate(body.attachment_ids, start=1):
            await ctx.session.execute(
                text(
                    "INSERT INTO c2c.task_attachments (task_id, org_id, document_id, position) VALUES (:t, :o, :d, :p)"
                ),
                {"t": task.id, "o": ctx.org_id, "d": document_id, "p": position},
            )
    except DBAPIError as e:  # deleted or made managers-only a moment ago: nothing is kept (rolled back)
        raise NotFound(ATTACHMENT_GONE, code="attachment_not_found") from e
    if body.attachment_ids:  # how many were attached: a file left out later is counted on the timeline
        n = len(body.attachment_ids)
        ctx.session.add(
            TaskEvent(
                task_id=task.id,
                org_id=ctx.org_id,
                type=attachments.ADDED,
                message=f"{n} file{'' if n == 1 else 's'} attached.",
                data={"count": n},
            )
        )
    _tell_who(ctx, body, task.id, agent_key, busy_with)
    if busy_with is None:
        # Set credits aside before anything runs; refused (402) when the company has too few left.
        # A waiting request does this when it starts (orchestrator._load).
        await credits.reserve(ctx.session, task.id, 0)
    await ctx.session.refresh(task)
    await audit.record(ctx.actor, "task.create", org_id=ctx.org_id, target_type="task", target_id=task.id)
    out = await _out(ctx, task)
    await ctx.session.commit()
    if busy_with is None:  # otherwise it starts when that one ends (orchestrator.start_waiting)
        orchestrator.schedule(task.id, ctx.org_id, ctx.actor.user.id)
    return out


async def _addressee(ctx: OrgContext, body: TaskIn) -> str | None:
    """The specialist this request is for: the one the person chose, or the one whose question it
    answers. None = the Executive AI decides."""
    key = body.agent_key
    if body.answers_task_id is not None:
        asked = await _get(ctx, body.answers_task_id)
        if asked.status != "needs_input":
            raise Conflict("The AI team is not waiting for an answer on this request.")
        if key is None:
            key = await ctx.session.scalar(
                select(TaskEvent.data["agent"].as_string())
                .where(TaskEvent.task_id == asked.id, TaskEvent.type == "task.addressed")
                .limit(1)
            )
    if key is None:
        return None
    agent = await ctx.session.scalar(select(Agent).where(Agent.key == key, Agent.active.is_(True)))
    if agent is None:
        raise Conflict("This AI employee is not available yet. Send your request to the Executive AI instead.")
    return agent.key if agent.kind == "specialist" else None


async def _busy_with(ctx: OrgContext, agent_key: str) -> Task | None:
    """This person's newest request that the AI employee still has to finish a part of."""
    open_tasks = (
        await ctx.session.execute(
            select(Task)
            .where(
                Task.org_id == ctx.org_id,
                Task.created_by == ctx.actor.user.id,
                or_(
                    Task.status == "queued",
                    # A run that stopped would never let the next one start.
                    and_(Task.status == "running", Task.updated_at > datetime.now(UTC) - orchestrator.STALE_AFTER),
                ),
            )
            .order_by(Task.created_at.desc())
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalars()
    for t in open_tasks:
        events: Sequence[Any] = (
            await ctx.session.execute(
                select(TaskEvent.type, TaskEvent.data).where(
                    TaskEvent.task_id == t.id,
                    TaskEvent.type.in_(("task.addressed", "plan.shared", "step.started", "step.completed")),
                )
            )
        ).all()
        named = {
            type_ for type_, d in events if d.get("agent") == agent_key or agent_key in list(d.get("agents") or [])
        }
        if named and "step.completed" not in named:
            return t
    return None


def _tell_who(ctx: OrgContext, body: TaskIn, task_id: uuid.UUID, agent_key: str | None, busy: Task | None) -> None:
    """On the timeline: who the request is for, what it waits for and which question it answers."""

    def add(on: uuid.UUID, type_: str, message: str, **data: str) -> None:
        ctx.session.add(TaskEvent(task_id=on, org_id=ctx.org_id, type=type_, message=message, data=data))

    if agent_key:
        add(task_id, "task.addressed", "You chose who should do this.", agent=agent_key)
    if agent_key and busy:
        add(task_id, "task.waiting", "This starts after the work before it.", agent=agent_key, after=str(busy.id))
    if body.answers_task_id:
        add(body.answers_task_id, "task.answered", "You answered the question.", by=str(task_id))


@router.get("/tasks", response_model=list[TaskSummaryOut])
async def list_tasks(ctx: OrgContext = READ) -> list[TaskSummaryOut]:
    rows = await ctx.session.execute(
        select(Task).where(Task.org_id == ctx.org_id).order_by(Task.created_at.desc()).limit(LIST_LIMIT)
    )
    return [_summary(t) for t in rows.scalars()]


async def recover(ctx: OrgContext, task: Task) -> Literal["none", "resumed", "failed"]:
    """Picks up a request whose run was interrupted (the server stopped while it ran, for example
    during a deploy) when its creator looks at it: it continues from its first unfinished step, at
    most MAX_RESUMES times; after that it is marked failed and can be tried again (E4-3). The
    reservation of credits made for the interrupted run still covers the continued one.

    Changes are not committed here: the caller reads what it needs first (the user context lasts
    one transaction), then commits and, after "resumed", schedules the run."""
    if task.status != "running" or task.created_by != ctx.actor.user.id:
        return "none"
    if datetime.now(UTC) - task.updated_at <= orchestrator.STALE_AFTER:
        return "none"
    # Lock and look again, so two page loads at once cannot start two runs.
    locked = (
        await ctx.session.execute(
            select(Task).where(Task.id == task.id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one()
    if locked.status != "running" or datetime.now(UTC) - locked.updated_at <= orchestrator.STALE_AFTER:
        return "none"
    resumes = (
        await ctx.session.execute(
            select(func.count()).where(TaskEvent.task_id == task.id, TaskEvent.type == "task.resumed")
        )
    ).scalar_one()
    steps = list((await ctx.session.execute(select(TaskStep).where(TaskStep.task_id == task.id))).scalars())
    now = datetime.now(UTC)
    if resumes < orchestrator.MAX_RESUMES:
        for step in steps:
            if step.status == "running":
                step.status = "pending"
        locked.status, locked.updated_at = "queued", now
        ctx.session.add(
            TaskEvent(
                task_id=task.id,
                org_id=ctx.org_id,
                type="task.resumed",
                message="The AI team was interrupted and is picking up where it left off.",
                data={},
            )
        )
        await ctx.session.flush()
        return "resumed"
    error = "The AI team was interrupted several times while working on this request. You can try again."
    for step in steps:
        if step.status == "running":
            step.status, step.error = "failed", "Interrupted"
    rates = credits.Rates.current()
    total = credits.task_price(steps, rates)
    await credits.settle(
        ctx.session, task.id, locked.attempts, total, {"rates": rates.as_dict(), "status": "interrupted"}
    )
    locked.status, locked.error, locked.failure_kind, locked.credits = "failed", error, "interrupted", total
    locked.finished_at = locked.updated_at = now
    ctx.session.add(
        TaskEvent(task_id=task.id, org_id=ctx.org_id, type="task.failed", message=error, data={"credits": str(total)})
    )
    await ctx.session.flush()
    return "failed"


async def _after_recover(ctx: OrgContext, task: Task, outcome: str) -> None:
    if outcome == "none":
        return
    await ctx.session.commit()
    if outcome == "resumed":
        orchestrator.schedule(task.id, ctx.org_id, ctx.actor.user.id)


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: uuid.UUID, ctx: OrgContext = READ) -> TaskOut:
    task = await _get(ctx, task_id)
    outcome = await recover(ctx, task)
    out = await _out(ctx, task)
    await _after_recover(ctx, task, outcome)
    return out


@router.get(
    "/tasks/{task_id}/export",
    response_class=Response,
    responses={200: {"content": {t: {} for t in export.MEDIA_TYPES.values()}, "description": "The file"}},
)
async def export_task(task_id: uuid.UUID, format: export.Format = Query(...), ctx: OrgContext = READ) -> Response:  # noqa: A002
    """A finished answer as a PDF, Word or Excel file (E6-6). Only its creator can see the request
    (row-level security), so only they can download it. Each download is audited."""
    task = await _get(ctx, task_id)
    if task.status != "completed" or not task.result:
        raise Conflict("Only a finished answer can be downloaded.")
    staff = await names.load(ctx.session, ctx.org_id)
    doc = export.document(task.title, task.created_at, names.in_answer(task.result, staff))
    content = await asyncio.to_thread(export.render, doc, format)
    name = export.filename(task.title, task.created_at, format)
    await audit.record(
        ctx.actor, "task.export", org_id=ctx.org_id, target_type="task", target_id=task.id, metadata={"format": format}
    )
    await ctx.session.commit()
    return Response(
        content,
        media_type=export.MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )


@router.post("/tasks/{task_id}/retry", response_model=TaskOut, status_code=status.HTTP_202_ACCEPTED)
async def retry_task(task_id: uuid.UUID, ctx: OrgContext = CREATE) -> TaskOut:
    """Runs a failed (or interrupted) task again from its first unfinished step. Finished steps
    are kept and not run again."""
    await require_feature(ctx, "ai_requests")
    task = await _get(ctx, task_id)
    interrupted = task.status == "running" and datetime.now(UTC) - task.updated_at > orchestrator.STALE_AFTER
    if task.status != "failed" and not interrupted:
        raise Conflict("Only a failed or interrupted task can be tried again")
    if task.status == "failed" and (task.failure_kind or "internal") not in orchestrator.RETRYABLE:
        raise Conflict("Trying this request again cannot help. Please send a smaller request, or contact C2C support.")
    await credits.reserve(ctx.session, task.id, task.attempts)
    task.status, task.error, task.failure_kind, task.updated_at = "queued", None, None, datetime.now(UTC)
    for step in (await ctx.session.execute(select(TaskStep).where(TaskStep.task_id == task.id))).scalars():
        if step.status in ("failed", "running"):
            step.status = "pending"
    ctx.session.add(
        TaskEvent(task_id=task.id, org_id=ctx.org_id, type="task.retry", message="You asked to try again.", data={})
    )
    await ctx.session.flush()
    await audit.record(ctx.actor, "task.retry", org_id=ctx.org_id, target_type="task", target_id=task.id)
    out = await _out(ctx, task)
    await ctx.session.commit()
    orchestrator.schedule(task.id, ctx.org_id, ctx.actor.user.id)
    return out


class CreditTransactionOut(BaseModel):
    id: int
    at: datetime
    kind: str
    amount: float
    balance_after: float
    task_id: uuid.UUID | None
    reason: str | None


class CreditsOut(BaseModel):
    balance: float
    reserved: float
    available: float
    # The ledger, newest first; empty unless the person may see billing (billing.read).
    transactions: list[CreditTransactionOut]


@router.get("/credits", response_model=CreditsOut)
async def get_credits(ctx: OrgContext = READ, changes_only: Annotated[bool, Query()] = False) -> CreditsOut:
    """The company's AI credits: what it has, what running requests have set aside, and (for
    people who may see billing) the history of every change. ``changes_only``: leave out the
    set-aside entries (reserve, release), which never change the balance."""
    await ctx.session.execute(text("SELECT c2c.plan_refresh()"))  # a new month's plan credits, if due
    w = await credits.wallet(ctx.session, ctx.org_id)
    balance, reserved = (w.balance, w.reserved) if w is not None else (0, 0)
    history: list[CreditTransactionOut] = []
    if "billing.read" in ctx.permissions:
        rows = await ctx.session.execute(
            select(CreditTransaction)
            .where(
                CreditTransaction.org_id == ctx.org_id,
                *([CreditTransaction.kind.in_(BALANCE_KINDS)] if changes_only else []),
            )
            .order_by(CreditTransaction.id.desc())
            .limit(LIST_LIMIT)
        )
        history = [
            CreditTransactionOut(
                id=r.id,
                at=r.created_at,
                kind=r.kind,
                amount=float(r.amount),
                balance_after=float(r.balance_after),
                task_id=r.task_id,
                reason=r.reason,
            )
            for r in rows.scalars()
        ]
    await ctx.session.commit()
    return CreditsOut(
        balance=float(balance), reserved=float(reserved), available=float(balance - reserved), transactions=history
    )


# ---------- AI usage (E4-6) ----------
class UsageTotals(BaseModel):
    calls: int
    failed_calls: int
    input_tokens: int
    output_tokens: int
    units: float
    credits: float


class UsageGroup(UsageTotals):
    key: str  # a day (YYYY-MM-DD), an AI employee's key or a model name


class UsageRecordOut(BaseModel):
    id: int
    at: datetime
    task_id: uuid.UUID
    agent: str
    purpose: str
    model: str
    outcome: str
    input_tokens: int
    output_tokens: int
    units: float
    credits: float
    latency_ms: int
    simulated: bool


class DayCharge(BaseModel):
    key: str  # a day (YYYY-MM-DD, UTC)
    credits: float


class UsageOut(BaseModel):
    days: int
    # What was really taken from the balance (the ledger). ``credits`` on the totals and groups is
    # the measured size of the AI work instead: it includes work that is never charged (a failed
    # step) and leaves out what is charged per request (tools, the smallest charge).
    charged: float
    charged_by_day: list[DayCharge]
    totals: UsageTotals
    by_day: list[UsageGroup]
    by_agent: list[UsageGroup]
    by_model: list[UsageGroup]
    # The latest calls, newest first.
    recent: list[UsageRecordOut]


def _usage_columns() -> list[Any]:
    return [
        func.count(UsageRecord.id),
        func.count(case((UsageRecord.outcome != "ok", 1))),
        func.coalesce(func.sum(UsageRecord.input_tokens), 0),
        func.coalesce(func.sum(UsageRecord.output_tokens), 0),
        func.coalesce(func.sum(UsageRecord.units), 0),
        func.coalesce(func.sum(UsageRecord.credits), 0),
    ]


def _totals(row: Any) -> dict[str, Any]:
    return {
        "calls": int(row[0]),
        "failed_calls": int(row[1]),
        "input_tokens": int(row[2]),
        "output_tokens": int(row[3]),
        "units": float(round(row[4], 3)),
        "credits": float(round(row[5], 3)),
    }


@router.get("/usage", response_model=UsageOut)
async def get_usage(ctx: OrgContext = BILLING, days: Annotated[int, Query(ge=1, le=366)] = 30) -> UsageOut:
    """Every AI call the company's requests made in the last ``days`` days: totals, per day, per
    AI employee and per model, and the latest calls (people who may see billing). Prompt and
    answer text are never part of usage records."""
    since = datetime.now(UTC) - timedelta(days=days)
    where = (UsageRecord.org_id == ctx.org_id, UsageRecord.created_at >= since)
    total = (await ctx.session.execute(select(*_usage_columns()).where(*where))).one()

    async def grouped(column: Any) -> list[UsageGroup]:
        rows = await ctx.session.execute(
            select(column, *_usage_columns()).where(*where).group_by(column).order_by(column)
        )
        return [UsageGroup(key=str(r[0]), **_totals(r[1:])) for r in rows]

    day = func.to_char(func.timezone("UTC", UsageRecord.created_at), "YYYY-MM-DD")
    recent = await ctx.session.execute(
        select(UsageRecord).where(*where).order_by(UsageRecord.id.desc()).limit(LIST_LIMIT)
    )
    charge_day = func.to_char(func.timezone("UTC", CreditTransaction.created_at), "YYYY-MM-DD")
    charges = (
        await ctx.session.execute(
            select(charge_day, func.sum(CreditTransaction.amount))
            .where(
                CreditTransaction.org_id == ctx.org_id,
                CreditTransaction.kind == "commit",
                CreditTransaction.created_at >= since,
            )
            .group_by(charge_day)
            .order_by(charge_day)
        )
    ).all()
    return UsageOut(
        days=days,
        charged=float(sum(c for _, c in charges)),
        charged_by_day=[DayCharge(key=d, credits=float(c)) for d, c in charges],
        totals=UsageTotals(**_totals(total)),
        by_day=await grouped(day),
        by_agent=await grouped(UsageRecord.agent_key),
        by_model=await grouped(UsageRecord.model),
        recent=[
            UsageRecordOut(
                id=r.id,
                at=r.created_at,
                task_id=r.task_id,
                agent=r.agent_key,
                purpose=r.purpose,
                model=r.model,
                outcome=r.outcome,
                input_tokens=r.input_tokens,
                output_tokens=r.output_tokens,
                units=float(r.units),
                credits=float(r.credits),
                latency_ms=r.latency_ms,
                simulated=r.simulated,
            )
            for r in recent.scalars()
        ],
    )


def _sse(event: str, data: dict[str, Any], event_id: int | None = None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.get("/tasks/{task_id}/stream", response_class=StreamingResponse)
async def stream_task(
    task_id: uuid.UUID,
    ctx: OrgContext = READ,
    after: Annotated[int, Query(ge=0)] = 0,
    last_event_id: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Live progress (Server-Sent Events): one ``progress`` message per new timeline entry, then
    ``done`` with the final status. Sends nothing about other tasks. After a dropped connection the
    browser sends Last-Event-ID and continues from there."""
    task = await _get(ctx, task_id)  # 404 unless this person may see the task
    await _after_recover(ctx, task, await recover(ctx, task))
    start = after
    if last_event_id and last_event_id.isdigit():
        start = max(start, int(last_event_id))
    who = orchestrator.Who(task_id=task_id, org_id=ctx.org_id, user_id=ctx.actor.user.id)
    async with orchestrator.task_session(who) as s:
        staff = await names.load(s, ctx.org_id)

    async def events() -> AsyncIterator[str]:
        last, opened, pinged = start, time.monotonic(), time.monotonic()
        while time.monotonic() - opened < STREAM_MAX_SECONDS:
            async with orchestrator.task_session(who) as s:
                task = await s.get(Task, task_id)
                rows = (
                    (
                        await s.execute(
                            select(TaskEvent)
                            .where(TaskEvent.task_id == task_id, TaskEvent.id > last)
                            .order_by(TaskEvent.id)
                            .limit(EVENT_LIMIT)
                        )
                    )
                    .scalars()
                    .all()
                )
                files = await file_names(s, rows)
            if task is None:  # access removed meanwhile
                yield _sse("done", {"status": "gone"})
                return
            for e in rows:
                last = e.id
                yield _sse("progress", event_out(e, staff, files).model_dump(mode="json"), e.id)
            if task.status in FINISHED and not rows:
                yield _sse("done", {"status": task.status})
                return
            if time.monotonic() - pinged >= STREAM_PING_SECONDS:
                pinged = time.monotonic()
                yield ": keep-alive\n\n"
            await asyncio.sleep(STREAM_POLL_SECONDS)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


# ---------- notes the AI team keeps in mind (E4-5, migration 0020) ----------
NOTES_PER_SCOPE = 50


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=3, max_length=500)
    scope: Literal["company", "personal"]
    agent_key: str | None = Field(default=None, description="Empty = for every AI employee")

    @field_validator("content")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Write at least 3 characters")
        return v


class NoteOut(BaseModel):
    id: str
    scope: Literal["company", "personal"]
    agent_key: str | None
    content: str
    created_at: datetime
    can_delete: bool


def _note_out(ctx: OrgContext, n: AgentMemory) -> NoteOut:
    company = n.user_id is None
    return NoteOut(
        id=str(n.id),
        scope="company" if company else "personal",
        agent_key=n.agent_key,
        content=n.content,
        created_at=n.created_at,
        can_delete=("settings.manage" in ctx.permissions) if company else n.user_id == ctx.actor.user.id,
    )


@router.get("/ai/notes", response_model=list[NoteOut])
async def list_notes(ctx: OrgContext = READ) -> list[NoteOut]:
    """The company's notes and this person's own notes (nobody else's)."""
    rows = await ctx.session.execute(
        select(AgentMemory)
        .where(AgentMemory.org_id == ctx.org_id)
        .order_by(AgentMemory.user_id.is_(None).desc(), AgentMemory.created_at.desc())
    )
    return [_note_out(ctx, n) for n in rows.scalars()]


@router.post("/ai/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
async def add_note(body: NoteIn, ctx: OrgContext = CREATE) -> NoteOut:
    company = body.scope == "company"
    if company and "settings.manage" not in ctx.permissions:
        raise Forbidden("Only people who manage the company's settings can add company notes")
    if body.agent_key is not None:
        agent = await ctx.session.get(Agent, body.agent_key)
        if agent is None or not agent.active:
            raise NotFound("AI employee not found")
    mine = AgentMemory.user_id.is_(None) if company else AgentMemory.user_id == ctx.actor.user.id
    count = (await ctx.session.execute(select(func.count()).where(AgentMemory.org_id == ctx.org_id, mine))).scalar_one()
    if count >= NOTES_PER_SCOPE:
        raise Conflict(f"There are already {NOTES_PER_SCOPE} notes here. Remove one first.")
    note = AgentMemory(
        id=uuid.uuid4(),
        org_id=ctx.org_id,
        user_id=None if company else ctx.actor.user.id,
        agent_key=body.agent_key,
        content=body.content,
        created_by=ctx.actor.user.id,
    )
    ctx.session.add(note)
    await ctx.session.flush()
    await ctx.session.refresh(note)
    if company:
        # The note itself is client content: the audit trail records that it was added, not its text.
        await audit.record(
            ctx.actor, "ai_note.add", org_id=ctx.org_id, target_type="ai_note", target_id=note.id,
            metadata={"scope": "company", "agent": body.agent_key},
        )  # fmt: skip
    out = _note_out(ctx, note)
    await ctx.session.commit()
    return out


@router.delete("/ai/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(note_id: uuid.UUID, ctx: OrgContext = READ) -> None:
    """Removes a note: a company note by people who manage settings, a personal note by its author."""
    note = (
        await ctx.session.execute(
            select(AgentMemory).where(AgentMemory.id == note_id, AgentMemory.org_id == ctx.org_id)
        )
    ).scalar_one_or_none()
    allowed = note is not None and (
        ("settings.manage" in ctx.permissions) if note.user_id is None else note.user_id == ctx.actor.user.id
    )
    if note is None or not allowed:
        raise NotFound("Note not found")
    company = note.user_id is None
    await ctx.session.delete(note)
    await ctx.session.flush()
    if company:
        await audit.record(
            ctx.actor, "ai_note.delete", org_id=ctx.org_id, target_type="ai_note", target_id=note_id,
            metadata={"scope": "company"},
        )  # fmt: skip
    await ctx.session.commit()
