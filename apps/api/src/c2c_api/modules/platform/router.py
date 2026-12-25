"""Platform (C2C staff) endpoints. Staff get no tenant rows through RLS; they see organisation
metadata only, via the c2c.platform_org_directory() function, and every access is audited."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from c2c_api.ai import orchestrator
from c2c_api.ai.tools import TOOLS
from c2c_api.core import audit
from c2c_api.core.deps import Actor, get_actor, require_mfa
from c2c_api.core.errors import AppError, Forbidden, NotFound
from c2c_api.modules.sales.router import PipelineSummary, pipeline_summary

router = APIRouter(prefix="/v1/platform", tags=["platform"])


class OrgDirectoryEntry(BaseModel):
    id: str
    name: str
    slug: str
    created_at: datetime
    deleted_at: datetime | None
    member_count: int
    credits_balance: float = 0
    credits_reserved: float = 0
    # The plan the company is on, if any (E8-1).
    plan_name: str | None = None
    plan_credits: float | None = None
    plan_next_credits_at: datetime | None = None
    plan_features: list[str] | None = None
    # AI use in the last 30 days (usage records, E4-6).
    ai_calls_30d: int = 0
    ai_units_30d: float = 0


@router.get("/orgs", response_model=list[OrgDirectoryEntry])
async def org_directory(actor: Actor = Depends(get_actor)) -> list[OrgDirectoryEntry]:
    require_mfa(actor)  # every C2C staff tool needs two-factor sign-in (D-27)
    try:
        rows = (await actor.session.execute(text("SELECT * FROM c2c.platform_org_directory()"))).mappings().all()
        # Before the balances: this also gives plan credits that have become due.
        plans = {
            p["org_id"]: p
            for p in (await actor.session.execute(text("SELECT * FROM c2c.platform_org_plans()"))).mappings()
        }
        wallets = {
            w["org_id"]: w
            for w in (await actor.session.execute(text("SELECT * FROM c2c.platform_credit_wallets()"))).mappings()
        }
        usage = {
            u["org_id"]: u
            for u in (await actor.session.execute(text("SELECT * FROM c2c.platform_ai_usage(30)"))).mappings()
        }
    except DBAPIError as exc:
        if "platform_permission_denied" in str(exc.orig):
            raise Forbidden("Missing permission: platform.orgs.read") from exc
        raise
    await audit.record(actor, "platform.orgs.listed", metadata={"count": len(rows)})
    await actor.session.commit()
    out = []
    for r in rows:
        w, u, p = wallets.get(r["id"]), usage.get(r["id"]), plans.get(r["id"])
        out.append(
            OrgDirectoryEntry(
                **{**r, "id": str(r["id"])},
                credits_balance=float(w["balance"]) if w else 0,
                credits_reserved=float(w["reserved"]) if w else 0,
                plan_name=p["plan_name"] if p else None,
                plan_credits=float(p["monthly_credits"]) if p else None,
                plan_next_credits_at=p["next_credits_at"] if p else None,
                plan_features=list(p["features"]) if p else None,
                ai_calls_30d=int(u["calls"]) if u else 0,
                ai_units_30d=float(round(u["units"], 3)) if u else 0,
            )
        )
    return out


# ---------- AI credits (E2-7) ----------
class CreditAdjustIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Positive adds credits, negative removes them.
    amount: Annotated[Decimal, Field(ge=-100000, le=100000, decimal_places=3)]
    reason: Annotated[str, Field(min_length=3, max_length=300)]


class CreditAdjustOut(BaseModel):
    applied: bool  # false = this exact request was already recorded (same Idempotency-Key)
    balance: float
    reserved: float


@router.post("/orgs/{org_id}/credits", response_model=CreditAdjustOut)
async def adjust_credits(
    org_id: uuid.UUID,
    body: CreditAdjustIn,
    actor: Actor = Depends(get_actor),
    idempotency_key: Annotated[str | None, Header(min_length=8, max_length=100)] = None,
) -> CreditAdjustOut:
    """Adds or removes an organisation's AI credits, with a reason (staff with
    platform.config.manage). Send the same Idempotency-Key again and nothing is added twice."""
    require_mfa(actor)
    if body.amount == 0:
        raise AppError("The amount cannot be zero", code="validation_error")
    key = f"adjust:{idempotency_key or uuid.uuid4()}"
    try:
        row = (
            (
                await actor.session.execute(
                    text("SELECT * FROM c2c.credit_adjust(:org, :amount, :reason, :key)"),
                    {"org": org_id, "amount": body.amount, "reason": body.reason.strip(), "key": key},
                )
            )
            .mappings()
            .one()
        )
    except DBAPIError as exc:
        message = str(exc.orig)
        if "platform_permission_denied" in message:
            raise Forbidden("Missing permission: platform.config.manage") from exc
        if "credit_org_not_found" in message:
            raise NotFound("Organisation not found") from exc
        if "credit_invalid_amount" in message:
            raise AppError("Give a non-zero amount and a reason", code="validation_error") from exc
        raise
    if row["applied"]:
        await audit.record(
            actor,
            "platform.credits.adjusted",
            target_type="organization",
            target_id=org_id,
            metadata={"amount": str(body.amount), "reason": body.reason.strip()[:300]},
        )
    await actor.session.commit()
    return CreditAdjustOut(
        applied=row["applied"], balance=float(row["new_balance"]), reserved=float(row["new_reserved"])
    )


class AuditEntry(BaseModel):
    id: int
    created_at: datetime
    action: str
    actor_email: str | None  # None = operator command line
    target_type: str | None
    target_email: str | None
    metadata: dict[str, Any]


@router.get("/audit", response_model=list[AuditEntry])
async def staff_audit_log(actor: Actor = Depends(get_actor), limit: int = Query(100, ge=1, le=500)) -> list[AuditEntry]:
    """Staff-level events only (role grants, staff tool use); never customer activity."""
    require_mfa(actor)
    try:
        rows = (
            (await actor.session.execute(text("SELECT * FROM c2c.platform_audit_log(:n)"), {"n": limit}))
            .mappings()
            .all()
        )
    except DBAPIError as exc:
        if "platform_permission_denied" in str(exc.orig):
            raise Forbidden("Missing permission: platform.audit.read") from exc
        raise
    await audit.record(actor, "platform.audit.viewed", metadata={"count": len(rows)})
    await actor.session.commit()
    return [AuditEntry(**r) for r in rows]


# ---------- founder overview ----------
class CustomerStats(BaseModel):
    """From the organisation directory (metadata only). Active = not deleted; members = the
    sum of active organisations' member counts; closed = organisations deleted in the window."""

    active_organisations: int
    active_members: int
    new_last_30_days: int
    new_previous_30_days: int
    closed_last_30_days: int


class EnquiryStats(BaseModel):
    """Website contact and booking enquiries. Awaiting reply = status still 'new'."""

    last_30_days: int
    previous_30_days: int
    awaiting_reply: int
    by_kind_last_30_days: dict[str, int]


class AiPeriod(BaseModel):
    """AI requests created in a window, by status, and the credits they used."""

    requests: int
    completed: int
    failed: int
    credits: float


class AiStats(BaseModel):
    """AI requests across all companies (staff function platform_ai_summary). Success rate =
    completed / (completed + failed), null when none finished; requests still waiting, running
    or asking a question count in requests only. Credits per completed request = credits used
    by all of the window's requests / completed, null when none completed."""

    last_30_days: AiPeriod
    previous_30_days: AiPeriod
    success_rate: float | None
    credits_per_completed: float | None


class ApprovalStats(BaseModel):
    """Approval requests still waiting for a decision, across all companies."""

    pending: int
    pending_over_2_days: int
    companies: int
    oldest_pending_at: datetime | None


class FounderOverview(BaseModel):
    """Each section is present only for staff holding its permission; null otherwise."""

    generated_at: datetime
    customers: CustomerStats | None
    enquiries: EnquiryStats | None
    sales: PipelineSummary | None
    ai: AiStats | None = None
    approvals: ApprovalStats | None = None


def _ai_period(rows: list[Any], period: str) -> AiPeriod:
    mine = [r for r in rows if r["period"] == period]

    def count(status: str) -> int:
        return sum(int(r["requests"]) for r in mine if r["status"] == status)

    return AiPeriod(
        requests=sum(int(r["requests"]) for r in mine),
        completed=count("completed"),
        failed=count("failed"),
        credits=float(round(sum(r["credits"] for r in mine), 3)),
    )


async def _has(actor: Actor, perm: str) -> bool:
    return bool((await actor.session.execute(text("SELECT c2c.has_platform_permission(:p)"), {"p": perm})).scalar())


@router.get("/overview", response_model=FounderOverview)
async def founder_overview(actor: Actor = Depends(get_actor)) -> FounderOverview:
    """Real counts only (spec Part 11: every metric from database records with a defined rule).
    AI requests and waiting approvals for staff who may read the AI log (platform.audit.read).
    Revenue, recurring revenue and churn arrive with card payments (Phase 8)."""
    require_mfa(actor)
    can = {
        p: await _has(actor, p)
        for p in ("platform.orgs.read", "platform.enquiries.read", "platform.sales.read", "platform.audit.read")
    }
    if not any(can.values()):
        raise Forbidden("Missing permission: a C2C staff role")
    now = datetime.now(UTC)
    d30, d60 = now - timedelta(days=30), now - timedelta(days=60)

    customers = None
    if can["platform.orgs.read"]:
        orgs = (await actor.session.execute(text("SELECT * FROM c2c.platform_org_directory()"))).mappings().all()
        active = [o for o in orgs if o["deleted_at"] is None]
        customers = CustomerStats(
            active_organisations=len(active),
            active_members=sum(int(o["member_count"]) for o in active),
            new_last_30_days=sum(1 for o in orgs if o["created_at"] > d30),
            new_previous_30_days=sum(1 for o in orgs if d60 < o["created_at"] <= d30),
            closed_last_30_days=sum(1 for o in orgs if o["deleted_at"] is not None and o["deleted_at"] > d30),
        )

    enquiries = None
    if can["platform.enquiries.read"]:
        rows = (await actor.session.execute(text("SELECT * FROM c2c.platform_enquiry_counts()"))).mappings().all()
        by_kind: dict[str, int] = {}
        for r in rows:
            by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + int(r["last_30_days"])
        enquiries = EnquiryStats(
            last_30_days=sum(int(r["last_30_days"]) for r in rows),
            previous_30_days=sum(int(r["previous_30_days"]) for r in rows),
            awaiting_reply=sum(int(r["total"]) for r in rows if r["status"] == "new"),
            by_kind_last_30_days=by_kind,
        )

    sales = await pipeline_summary(actor) if can["platform.sales.read"] else None

    ai = approvals = None
    if can["platform.audit.read"]:
        rows = list((await actor.session.execute(text("SELECT * FROM c2c.platform_ai_summary(30)"))).mappings())
        cur = _ai_period(rows, "current")
        done = cur.completed + cur.failed
        ai = AiStats(
            last_30_days=cur,
            previous_30_days=_ai_period(rows, "previous"),
            success_rate=round(cur.completed / done, 4) if done else None,
            credits_per_completed=round(cur.credits / cur.completed, 3) if cur.completed else None,
        )
        a = (await actor.session.execute(text("SELECT * FROM c2c.platform_approval_summary()"))).mappings().one()
        approvals = ApprovalStats(
            pending=int(a["pending"]),
            pending_over_2_days=int(a["pending_over_2_days"]),
            companies=int(a["companies"]),
            oldest_pending_at=a["oldest_pending_at"],
        )
    await audit.record(actor, "platform.overview.viewed", metadata={k: v for k, v in can.items()})
    await actor.session.commit()
    return FounderOverview(
        generated_at=now, customers=customers, enquiries=enquiries, sales=sales, ai=ai, approvals=approvals
    )


# ---------- AI execution log (E4-8) ----------
AIRunStatus = Literal["queued", "running", "needs_input", "completed", "failed"]
AIFailureKind = Literal["provider", "allowance", "limit", "credit_cap", "setup", "step", "interrupted", "internal"]


class AIRun(BaseModel):
    """One AI request, without any client text (no request, title, answer or work)."""

    task_id: str
    org_id: str
    org_name: str
    status: str
    # A running request without progress for longer than STALE_AFTER: its run was interrupted.
    stalled: bool
    failure_kind: str | None
    error: str | None  # the system's own message, never client text
    attempts: int
    simulated: bool
    steps: int
    calls: int
    failed_calls: int
    units: float
    credits: float
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime


class AIRunStep(BaseModel):
    position: int
    kind: str
    agent_key: str
    status: str
    model: str | None
    input_tokens: int
    output_tokens: int
    units: float
    tool_calls: int
    attempts: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None


class AIRunEvent(BaseModel):
    id: int
    type: str
    tool: str | None  # only names of real tools; anything else the AI asked for shows as "other"
    limit: str | None
    at: datetime


class AIRunCall(BaseModel):
    id: int
    agent_key: str
    purpose: str
    model: str
    outcome: str
    error_kind: str | None
    input_tokens: int
    output_tokens: int
    units: float
    latency_ms: int
    simulated: bool
    at: datetime


class AIRunDetail(AIRun):
    step_list: list[AIRunStep]
    events: list[AIRunEvent]
    ai_calls: list[AIRunCall]


def _run(r: Any) -> AIRun:
    stalled = r["status"] == "running" and datetime.now(UTC) - r["updated_at"] > orchestrator.STALE_AFTER
    return AIRun(
        **{
            **r,
            "task_id": str(r["task_id"]),
            "org_id": str(r["org_id"]),
            "units": float(r["units"]),
            "credits": float(r["credits"]),
        },
        stalled=stalled,
    )


async def _log_query(actor: Actor, sql: str, params: dict[str, Any]) -> list[Any]:
    try:
        return list((await actor.session.execute(text(sql), params)).mappings().all())
    except DBAPIError as exc:
        if "platform_permission_denied" in str(exc.orig):
            raise Forbidden("Missing permission: platform.audit.read") from exc
        raise


@router.get("/ai/runs", response_model=list[AIRun])
async def ai_runs(
    actor: Actor = Depends(get_actor),
    days: int = Query(7, ge=1, le=366),
    status: AIRunStatus | None = None,
    failure_kind: AIFailureKind | None = None,
    org_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
) -> list[AIRun]:
    """AI requests across organisations, newest first, for finding and fixing problems. Run
    details only: client text is never included."""
    require_mfa(actor)
    rows = await _log_query(
        actor,
        "SELECT * FROM c2c.platform_ai_runs(:days, :status, :kind, :org, NULL, :limit)",
        {"days": days, "status": status, "kind": failure_kind, "org": org_id, "limit": limit},
    )
    await audit.record(
        actor,
        "platform.ai_runs.listed",
        metadata={"count": len(rows), "days": days, "status": status, "failure_kind": failure_kind},
    )
    await actor.session.commit()
    return [_run(r) for r in rows]


@router.get("/ai/runs/{task_id}", response_model=AIRunDetail)
async def ai_run(task_id: uuid.UUID, actor: Actor = Depends(get_actor)) -> AIRunDetail:
    """One AI request: its steps, timeline and every AI call, without client text."""
    require_mfa(actor)
    found = await _log_query(actor, "SELECT * FROM c2c.platform_ai_runs(1, NULL, NULL, NULL, :t, 1)", {"t": task_id})
    if not found:
        raise NotFound("AI request not found")
    params = {"t": task_id}
    steps = await _log_query(actor, "SELECT * FROM c2c.platform_ai_run_steps(:t)", params)
    events = await _log_query(actor, "SELECT * FROM c2c.platform_ai_run_events(:t)", params)
    calls = await _log_query(actor, "SELECT * FROM c2c.platform_ai_run_calls(:t)", params)
    await audit.record(actor, "platform.ai_run.viewed", target_type="task", target_id=task_id)
    await actor.session.commit()
    return AIRunDetail(
        **_run(found[0]).model_dump(),
        step_list=[AIRunStep(**{**s, "position": s["task_position"], "units": float(s["units"])}) for s in steps],
        events=[
            AIRunEvent(
                id=e["id"],
                type=e["type"],
                tool=(e["tool"] if e["tool"] in TOOLS else "other") if e["tool"] else None,
                limit=e["limit_kind"],
                at=e["at"],
            )
            for e in events
        ],
        ai_calls=[AIRunCall(**{**c, "units": float(c["units"]), "at": c["created_at"]}) for c in calls],
    )


# ---------- AI employees' prompt versions (E4-4) ----------
class AgentEntry(BaseModel):
    key: str
    name: str
    kind: str
    active: bool
    prompt_version: int
    model_tier: str
    allowed_tools: list[str]
    max_tool_calls: int
    max_output_tokens: int
    updated_at: datetime


class AgentVersionOut(BaseModel):
    version: int
    active: bool
    system_prompt: str
    model_tier: str
    allowed_tools: list[str]
    max_tool_calls: int
    max_output_tokens: int
    note: str
    created_by: str | None
    created_at: datetime


class AgentVersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system_prompt: str = Field(min_length=20, max_length=8000)
    model_tier: Literal["large", "small"]
    allowed_tools: list[str] = Field(default_factory=list, max_length=10)
    max_tool_calls: int = Field(ge=0, le=10)
    max_output_tokens: int = Field(ge=100, le=8000)
    note: str = Field(min_length=3, max_length=300, description="What changed and why")


class AgentVersionAdded(BaseModel):
    agent: str
    version: int


class AgentActivated(BaseModel):
    agent: str
    active_version: int
    previous_version: int


async def _agents_call(actor: Actor, sql: str, params: dict[str, Any]) -> list[Any]:
    try:
        return list((await actor.session.execute(text(sql), params)).mappings().all())
    except DBAPIError as exc:
        message = str(exc.orig)
        if "platform_permission_denied" in message:
            raise Forbidden("Missing permission: platform.agents.manage") from exc
        if "agent_version_not_found" in message:
            raise NotFound("Version not found") from exc
        if "agent_not_found" in message:
            raise NotFound("AI employee not found") from exc
        raise


async def _require_agents_manage(actor: Actor) -> None:
    require_mfa(actor)
    if not await _has(actor, "platform.agents.manage"):
        raise Forbidden("Missing permission: platform.agents.manage")


@router.get("/agents", response_model=list[AgentEntry])
async def list_agents_for_staff(actor: Actor = Depends(get_actor)) -> list[AgentEntry]:
    """The AI employees with their active version and settings."""
    await _require_agents_manage(actor)
    rows = (
        (
            await actor.session.execute(
                text(
                    "SELECT key, name, kind, active, prompt_version, model_tier, allowed_tools, max_tool_calls,"
                    " max_output_tokens, updated_at FROM c2c.agents ORDER BY kind, name"
                )
            )
        )
        .mappings()
        .all()
    )
    return [AgentEntry(**{**r, "allowed_tools": list(r["allowed_tools"])}) for r in rows]


@router.get("/agents/{key}/versions", response_model=list[AgentVersionOut])
async def agent_versions(key: str, actor: Actor = Depends(get_actor)) -> list[AgentVersionOut]:
    """Every version of an AI employee's instructions, newest first."""
    require_mfa(actor)
    rows = await _agents_call(actor, "SELECT * FROM c2c.platform_agent_versions(:k)", {"k": key})
    return [
        AgentVersionOut(
            **{
                **r,
                "allowed_tools": list(r["allowed_tools"]),
                "created_by": str(r["created_by"]) if r["created_by"] else None,
            }
        )
        for r in rows
    ]


@router.post("/agents/{key}/versions", response_model=AgentVersionAdded, status_code=201)
async def add_agent_version(key: str, body: AgentVersionIn, actor: Actor = Depends(get_actor)) -> AgentVersionAdded:
    """Adds a new version. It is not used until it is activated."""
    require_mfa(actor)
    unknown = sorted(set(body.allowed_tools) - set(TOOLS))
    if unknown:
        raise AppError(f"Unknown tools: {', '.join(unknown)}")
    rows = await _agents_call(
        actor,
        "SELECT c2c.platform_agent_version_add(:k, :p, :t, :tools, :calls, :tokens, :note) AS version",
        {
            "k": key,
            "p": body.system_prompt,
            "t": body.model_tier,
            "tools": sorted(set(body.allowed_tools)),
            "calls": body.max_tool_calls,
            "tokens": body.max_output_tokens,
            "note": body.note,
        },
    )
    version = int(rows[0]["version"])
    await audit.record(
        actor,
        "platform.agent_version.added",
        target_type="agent",
        metadata={"agent": key, "version": version, "note": body.note},
    )
    await actor.session.commit()
    return AgentVersionAdded(agent=key, version=version)


@router.post("/agents/{key}/versions/{version}/activate", response_model=AgentActivated)
async def activate_agent_version(key: str, version: int, actor: Actor = Depends(get_actor)) -> AgentActivated:
    """Makes a version the one new requests use (also to go back to an earlier one). Requests
    already running keep the version they started with."""
    require_mfa(actor)
    before = await _agents_call(actor, "SELECT prompt_version FROM c2c.agents WHERE key = :k", {"k": key})
    if not before:
        raise NotFound("AI employee not found")
    await _agents_call(actor, "SELECT c2c.platform_agent_version_activate(:k, :v)", {"k": key, "v": version})
    previous = int(before[0]["prompt_version"])
    await audit.record(
        actor,
        "platform.agent_version.activated",
        target_type="agent",
        metadata={"agent": key, "version": version, "previous": previous},
    )
    await actor.session.commit()
    return AgentActivated(agent=key, active_version=version, previous_version=previous)
