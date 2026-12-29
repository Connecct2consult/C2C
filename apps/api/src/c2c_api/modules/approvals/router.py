"""Approvals of AI actions (backlog E6-3, spec Part 6.4).

An AI employee asks for an action with the ``actions.propose`` tool. A level-2 action waits here as
``pending`` until a member with ``approvals.decide`` approves it (it is then carried out at once, in
that member's session), rejects it or asks for changes. The person who asked cannot decide their
own request unless the organisation allows it for that action. Level-3 actions are listed as
``restricted`` and can never be decided or carried out. Every decision is kept and audited; the
database enforces the same rules (migration 0022).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from c2c_api.ai import actions
from c2c_api.ai.tools import has_permission
from c2c_api.core import audit, notify
from c2c_api.core.deps import OrgContext, require
from c2c_api.core.errors import Conflict, Forbidden, NotFound
from c2c_api.db.models import ApprovalDecision, ApprovalPolicy, ApprovalRequest, User
from c2c_api.modules.team import names

router = APIRouter(prefix="/v1/orgs/{org_id}/approvals", tags=["approvals"])

READ = Depends(require("tasks.read"))
DECIDE = Depends(require("approvals.decide"))
SETTINGS = Depends(require("settings.manage"))

Status = Literal["pending", "approved", "rejected", "changes_requested", "executed", "failed", "restricted"]
Decision = Literal["approved", "rejected", "changes_requested"]


class DecisionOut(BaseModel):
    decision: str
    comment: str | None
    decided_by: str
    decided_by_name: str | None
    at: datetime


class ApprovalOut(BaseModel):
    id: str
    action_type: str
    action_label: str
    level: int
    summary: str
    status: Status
    agent_key: str | None
    agent_name: str | None  # what this company calls it
    agent_title: str | None  # its job title, e.g. "Finance AI"
    agent_face: str | None
    task_id: str | None
    requested_by: str
    requested_by_name: str | None
    requested_by_me: bool
    can_decide: bool
    execution_result: str | None
    created_at: datetime
    decided_at: datetime | None


class ApprovalDetail(ApprovalOut):
    details: dict[str, Any]
    decisions: list[DecisionOut]


class DecideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    comment: str | None = Field(default=None, max_length=1000)


class PolicyOut(BaseModel):
    action_type: str
    label: str
    level: int
    allow_self_approval: bool
    can_change: bool


class PolicyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allow_self_approval: bool


async def _self_allowed(ctx: OrgContext, action_type: str) -> bool:
    row = await ctx.session.get(ApprovalPolicy, (ctx.org_id, action_type))
    return bool(row and row.allow_self_approval)


def _name(u: User | None) -> str | None:
    return (u.display_name or u.email) if u else None


@dataclass(frozen=True, slots=True)
class _Known:
    """What showing requests needs from other tables, read once for all of them."""

    people: dict[uuid.UUID, User]
    agents: names.Staff
    self_allowed: set[str]  # action types the person who asked may approve themselves


async def _known(ctx: OrgContext, rows: Sequence[ApprovalRequest], decisions: Sequence[ApprovalDecision]) -> _Known:
    s = ctx.session
    users = {r.requested_by for r in rows} | {r.decided_by for r in rows if r.decided_by}
    users |= {d.decided_by for d in decisions}
    people = (await s.execute(select(User).where(User.id.in_(users)))).scalars().all()
    agents = await names.load(s, ctx.org_id)
    allowed = select(ApprovalPolicy.action_type).where(
        ApprovalPolicy.org_id == ctx.org_id, ApprovalPolicy.allow_self_approval
    )
    return _Known({u.id: u for u in people}, agents, set((await s.execute(allowed)).scalars()))


async def _detail(ctx: OrgContext, r: ApprovalRequest) -> ApprovalDetail:
    decisions = (
        (
            await ctx.session.execute(
                select(ApprovalDecision).where(ApprovalDecision.request_id == r.id).order_by(ApprovalDecision.id)
            )
        )
        .scalars()
        .all()
    )
    known = await _known(ctx, [r], decisions)
    return ApprovalDetail(
        **_out(ctx, r, known).model_dump(),
        details={k: v for k, v in r.payload.items() if k != "record_id"},
        decisions=[
            DecisionOut(
                decision=d.decision,
                comment=d.comment,
                decided_by=str(d.decided_by),
                decided_by_name=_name(known.people.get(d.decided_by)),
                at=d.created_at,
            )
            for d in decisions
        ],
    )


def _out(ctx: OrgContext, r: ApprovalRequest, known: _Known) -> ApprovalOut:
    agent = known.agents.get(r.agent_key) if r.agent_key else None
    mine = r.requested_by == ctx.actor.user.id
    can_decide = (
        r.status == "pending"
        and r.level == 2
        and "approvals.decide" in ctx.permissions
        and (not mine or r.action_type in known.self_allowed)
    )
    return ApprovalOut.model_validate(
        {
            "id": str(r.id),
            "action_type": r.action_type,
            "action_label": actions.label_of(r.action_type),
            "level": r.level,
            "summary": r.summary,
            "status": r.status,
            "agent_key": r.agent_key,
            "agent_name": agent.name if agent else None,
            "agent_title": agent.title if agent else None,
            "agent_face": agent.face if agent else None,
            "task_id": str(r.task_id) if r.task_id else None,
            "requested_by": str(r.requested_by),
            "requested_by_name": _name(known.people.get(r.requested_by)),
            "requested_by_me": mine,
            "can_decide": can_decide,
            "execution_result": r.execution_result,
            "created_at": r.created_at,
            "decided_at": r.decided_at,
        }
    )


@router.get("", response_model=list[ApprovalOut])
async def list_approvals(
    ctx: OrgContext = READ,
    status: Status | None = None,
    task_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[ApprovalOut]:
    """Requests this person may see: their own, or all of the company's if they may approve.
    `task_id` keeps those from one AI request (the Command Center shows them beside it)."""
    stmt = select(ApprovalRequest).where(ApprovalRequest.org_id == ctx.org_id)
    if status:
        stmt = stmt.where(ApprovalRequest.status == status)
    if task_id:
        stmt = stmt.where(ApprovalRequest.task_id == task_id)
    rows = (await ctx.session.execute(stmt.order_by(ApprovalRequest.created_at.desc()).limit(limit))).scalars().all()
    known = await _known(ctx, rows, [])
    return [_out(ctx, r, known) for r in rows]


async def waiting_for(ctx: OrgContext, limit: int = 20) -> list[ApprovalOut]:
    """What waits for this person's decision, oldest first (the live office)."""
    if not await has_permission(ctx.session, ctx.org_id, "approvals.decide"):
        return []
    pending = select(ApprovalRequest).where(ApprovalRequest.org_id == ctx.org_id, ApprovalRequest.status == "pending")
    rows = (await ctx.session.execute(pending.order_by(ApprovalRequest.created_at).limit(200))).scalars().all()
    known = await _known(ctx, rows, [])
    return [a for a in (_out(ctx, r, known) for r in rows) if a.can_decide][:limit]


@router.get("/policies", response_model=list[PolicyOut])
async def list_policies(ctx: OrgContext = READ) -> list[PolicyOut]:
    """Every action and whether the person who asked may approve it themselves."""
    rows = (await ctx.session.execute(select(ApprovalPolicy).where(ApprovalPolicy.org_id == ctx.org_id))).scalars()
    allowed = {p.action_type: p.allow_self_approval for p in rows}
    manage = "settings.manage" in ctx.permissions
    out = [
        PolicyOut(
            action_type=k, label=a.label, level=a.level, allow_self_approval=allowed.get(k, False), can_change=manage
        )
        for k, a in actions.RECORD_ACTIONS.items()
    ]
    out += [
        PolicyOut(action_type=k, label=label, level=3, allow_self_approval=False, can_change=False)
        for k, label in actions.RESTRICTED.items()
    ]
    return out


@router.put("/policies/{action_type}", response_model=PolicyOut)
async def set_policy(action_type: str, body: PolicyIn, ctx: OrgContext = SETTINGS) -> PolicyOut:
    level = actions.level_of(action_type)
    if level is None:
        raise NotFound("Unknown action")
    if level == 3:
        raise Conflict("Restricted actions are never approved or carried out by C2C")
    row = await ctx.session.get(ApprovalPolicy, (ctx.org_id, action_type))
    if row is None:
        row = ApprovalPolicy(org_id=ctx.org_id, action_type=action_type, updated_by=ctx.actor.user.id)
        ctx.session.add(row)
    row.allow_self_approval = body.allow_self_approval
    row.updated_by = ctx.actor.user.id
    row.updated_at = datetime.now(UTC)
    await ctx.session.flush()
    await audit.record(
        ctx.actor, "approval_policy.update", org_id=ctx.org_id, target_type="approval_policy",
        metadata={"action": action_type, "allow_self_approval": body.allow_self_approval},
    )  # fmt: skip
    out = PolicyOut(
        action_type=action_type,
        label=actions.label_of(action_type),
        level=level,
        allow_self_approval=body.allow_self_approval,
        can_change=True,
    )
    await ctx.session.commit()
    return out


async def _get(ctx: OrgContext, approval_id: uuid.UUID, *, lock: bool = False) -> ApprovalRequest:
    stmt = select(ApprovalRequest).where(ApprovalRequest.id == approval_id, ApprovalRequest.org_id == ctx.org_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    row = (await ctx.session.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise NotFound("Approval request not found")
    return row


@router.get("/{approval_id}", response_model=ApprovalDetail)
async def get_approval(approval_id: uuid.UUID, ctx: OrgContext = READ) -> ApprovalDetail:
    return await _detail(ctx, await _get(ctx, approval_id))


@router.post("/{approval_id}/decide", response_model=ApprovalDetail)
async def decide(approval_id: uuid.UUID, body: DecideIn, ctx: OrgContext = DECIDE) -> ApprovalDetail:
    """Approve (the action is carried out at once), reject, or ask for changes."""
    seen = await _get(ctx, approval_id)
    if seen.level == 3:
        raise Conflict("This is a restricted action: C2C never approves or carries it out")
    if seen.status != "pending":
        raise Conflict("This request has already been decided")
    # Locked for the decision (the row lock follows the database's update rules, which cover
    # only pending or approved level-2 requests); re-checked after waiting for the lock.
    try:
        r = await _get(ctx, approval_id, lock=True)
    except NotFound as exc:  # decided by someone else meanwhile
        raise Conflict("This request has already been decided") from exc
    if r.status != "pending":
        raise Conflict("This request has already been decided")
    if r.requested_by == ctx.actor.user.id and not await _self_allowed(ctx, r.action_type):
        raise Forbidden("You cannot decide on an action from your own request. Ask someone else who can approve.")
    action = actions.RECORD_ACTIONS[r.action_type]
    if body.decision == "approved" and action.permission not in ctx.permissions:
        raise Forbidden(f"Approving this needs the {action.permission} permission")
    me = ctx.actor.user.id
    now = datetime.now(UTC)
    comment = (body.comment or "").strip() or None
    ctx.session.add(
        ApprovalDecision(request_id=r.id, org_id=ctx.org_id, decided_by=me, decision=body.decision, comment=comment)
    )
    await ctx.session.flush()
    r.status, r.decided_by, r.decided_at, r.updated_at = body.decision, me, now, now
    await ctx.session.flush()
    if body.decision == "approved":
        done, result = await actions.execute(ctx.session, r)
        r.status, r.execution_result = ("executed" if done else "failed"), result
        await ctx.session.flush()
        if done:
            await audit.record(
                ctx.actor, f"{r.action_type.split('.')[0]}.updated", org_id=ctx.org_id,
                target_type=r.action_type.split(".")[0], target_id=str(r.payload.get("record_id")),
                metadata={"via": "approval", "approval_id": str(r.id), "to_status": r.payload.get("to_status")},
            )  # fmt: skip
    # The person who asked hears what happened (unless they decided it themselves).
    await notify.org(
        ctx.session, ctx.org_id, "approval.decided", permission="tasks.read", entity_id=r.id,
        subject=r.summary[:200], detail=r.status, only_user=r.requested_by,
    )  # fmt: skip
    await audit.record(
        ctx.actor, "approval.decide", org_id=ctx.org_id, target_type="approval_request", target_id=r.id,
        metadata={"decision": body.decision, "action": r.action_type, "status": r.status},
    )  # fmt: skip
    out = await _detail(ctx, r)
    await ctx.session.commit()
    return out
