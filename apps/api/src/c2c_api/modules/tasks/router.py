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
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import case, func, select

from c2c_api.ai import credits, orchestrator
from c2c_api.core import audit, ratelimit
from c2c_api.core.deps import OrgContext, require
from c2c_api.core.errors import Conflict, NotFound
from c2c_api.db.models import Agent, CreditTransaction, Task, TaskEvent, TaskStep, UsageRecord

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["tasks"])

READ = Depends(require("tasks.read"))
BILLING = Depends(require("billing.read"))
CREATE = Depends(require("tasks.create"))
LIST_LIMIT = 50
EVENT_LIMIT = 200
FINISHED = ("completed", "failed", "needs_input")
# Live progress: how often the stream looks for new events, how often it sends a keep-alive line,
# and how long one connection stays open (the browser reconnects after that if still running).
STREAM_POLL_SECONDS = 1.0
STREAM_PING_SECONDS = 15.0
STREAM_MAX_SECONDS = 300.0


class TaskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: Annotated[str, Field(min_length=5, max_length=4000)]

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


class StepOut(BaseModel):
    position: int
    kind: str
    agent_key: str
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


class EventOut(BaseModel):
    id: int
    at: datetime
    type: str
    message: str


class TaskOut(TaskSummaryOut):
    request: str
    result: str | None
    error: str | None
    input_tokens: int
    output_tokens: int
    units: float
    credits: float
    attempts: int
    started_at: datetime | None
    steps: list[StepOut]
    events: list[EventOut]


class AgentOut(BaseModel):
    key: str
    name: str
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
    )


async def _get(ctx: OrgContext, task_id: uuid.UUID) -> Task:
    task = (
        await ctx.session.execute(select(Task).where(Task.id == task_id, Task.org_id == ctx.org_id))
    ).scalar_one_or_none()
    if task is None:
        raise NotFound("Task not found")
    return task


async def _out(ctx: OrgContext, t: Task) -> TaskOut:
    steps = (
        await ctx.session.execute(select(TaskStep).where(TaskStep.task_id == t.id).order_by(TaskStep.position))
    ).scalars()
    events = (
        await ctx.session.execute(
            select(TaskEvent).where(TaskEvent.task_id == t.id).order_by(TaskEvent.id.desc()).limit(EVENT_LIMIT)
        )
    ).scalars()
    return TaskOut(
        **_summary(t).model_dump(),
        request=t.request,
        result=t.result,
        error=t.error,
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
        events=[EventOut(id=e.id, at=e.at, type=e.type, message=e.message) for e in reversed(list(events))],
    )


@router.get("/agents", response_model=list[AgentOut])
async def list_agents(ctx: OrgContext = READ) -> list[AgentOut]:
    """The AI employees available to this organisation."""
    rows = (
        await ctx.session.execute(select(Agent).where(Agent.active.is_(True)).order_by(Agent.kind, Agent.name))
    ).scalars()
    return [AgentOut(key=a.key, name=a.name, description=a.description, kind=a.kind) for a in rows]


@router.post("/tasks", response_model=TaskOut, status_code=status.HTTP_202_ACCEPTED)
async def create_task(body: TaskIn, ctx: OrgContext = CREATE) -> TaskOut:
    await ratelimit.check(ratelimit.AI_TASK_CREATE, str(ctx.actor.user.id))
    task = Task(
        id=uuid.uuid4(),
        org_id=ctx.org_id,
        created_by=ctx.actor.user.id,
        title=_title(body.request),
        request=body.request,
        status="queued",
    )
    ctx.session.add(task)
    await ctx.session.flush()
    # Set credits aside before anything runs; refused (402) when the company has too few left.
    await credits.reserve(ctx.session, task.id, 0)
    await ctx.session.refresh(task)
    await audit.record(ctx.actor, "task.create", org_id=ctx.org_id, target_type="task", target_id=task.id)
    out = await _out(ctx, task)
    await ctx.session.commit()
    orchestrator.schedule(task.id, ctx.org_id, ctx.actor.user.id)
    return out


@router.get("/tasks", response_model=list[TaskSummaryOut])
async def list_tasks(ctx: OrgContext = READ) -> list[TaskSummaryOut]:
    rows = await ctx.session.execute(
        select(Task).where(Task.org_id == ctx.org_id).order_by(Task.created_at.desc()).limit(LIST_LIMIT)
    )
    return [_summary(t) for t in rows.scalars()]


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: uuid.UUID, ctx: OrgContext = READ) -> TaskOut:
    return await _out(ctx, await _get(ctx, task_id))


@router.post("/tasks/{task_id}/retry", response_model=TaskOut, status_code=status.HTTP_202_ACCEPTED)
async def retry_task(task_id: uuid.UUID, ctx: OrgContext = CREATE) -> TaskOut:
    """Runs a failed (or interrupted) task again from its first unfinished step. Finished steps
    are kept and not run again."""
    task = await _get(ctx, task_id)
    interrupted = task.status == "running" and datetime.now(UTC) - task.updated_at > orchestrator.STALE_AFTER
    if task.status != "failed" and not interrupted:
        raise Conflict("Only a failed or interrupted task can be tried again")
    await credits.reserve(ctx.session, task.id, task.attempts)
    task.status, task.error, task.updated_at = "queued", None, datetime.now(UTC)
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
async def get_credits(ctx: OrgContext = READ) -> CreditsOut:
    """The company's AI credits: what it has, what running requests have set aside, and (for
    people who may see billing) the history of every change."""
    w = await credits.wallet(ctx.session, ctx.org_id)
    balance, reserved = (w.balance, w.reserved) if w is not None else (0, 0)
    history: list[CreditTransactionOut] = []
    if "billing.read" in ctx.permissions:
        rows = await ctx.session.execute(
            select(CreditTransaction)
            .where(CreditTransaction.org_id == ctx.org_id)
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


class UsageOut(BaseModel):
    days: int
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
    return UsageOut(
        days=days,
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
    await _get(ctx, task_id)  # 404 unless this person may see the task
    start = after
    if last_event_id and last_event_id.isdigit():
        start = max(start, int(last_event_id))
    who = orchestrator.Who(task_id=task_id, org_id=ctx.org_id, user_id=ctx.actor.user.id)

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
            if task is None:  # access removed meanwhile
                yield _sse("done", {"status": "gone"})
                return
            for e in rows:
                last = e.id
                yield _sse("progress", {"id": e.id, "at": e.at, "type": e.type, "message": e.message}, e.id)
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
