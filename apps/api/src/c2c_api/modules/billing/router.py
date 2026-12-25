"""Plans (backlog E8-1, E8-4, E8-6): what C2C sells, and which plan a company is on. The rules and
the monthly credits live in the database (migration 0031). Payment is by hand until Stripe (E8-2)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from c2c_api.core import audit
from c2c_api.core.deps import Actor, OrgContext, get_actor, require, require_mfa
from c2c_api.core.errors import AppError, Forbidden, NotFound
from c2c_api.modules.billing.features import Feature

staff_router = APIRouter(prefix="/v1/platform", tags=["plans"])
org_router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["plans"])

Cents = Annotated[int, Field(ge=0, le=100_000_000)]
CreditAmount = Annotated[Decimal, Field(ge=0, le=100_000, decimal_places=3)]

_ERRORS: dict[str, AppError] = {
    "platform_permission_denied": Forbidden("Missing permission: platform.config.manage"),
    "plan_org_not_found": NotFound("Organisation not found"),
    "plan_not_available": AppError("This plan is not on offer", code="plan_not_available"),
    "plan_price_missing": AppError("This plan has no fixed price: give the price agreed", code="plan_price_missing"),
    "plan_credits_missing": AppError(
        "This plan has no monthly credits yet: set them on the plan, or give them here", code="plan_credits_missing"
    ),
    "plan_reason_missing": AppError("Give a reason", code="validation_error"),
    "plan_feature_unknown": AppError("Unknown feature", code="validation_error"),
    "plan_key_reused": AppError("This form was already used. Open the page again.", code="validation_error"),
}


async def _staff_sql(actor: Actor, sql: str, params: dict[str, Any] | None = None) -> Any:
    require_mfa(actor)
    try:
        return await actor.session.execute(text(sql), params or {})
    except DBAPIError as exc:
        message = str(exc.orig)
        for code, error in _ERRORS.items():
            if code in message:
                raise type(error)(error.message, code=error.code) from exc
        raise


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Annotated[str, Field(min_length=1, max_length=60)]
    description: Annotated[str, Field(max_length=300)] = ""
    monthly_cents: Cents | None  # none: agreed with each customer
    setup_cents: Cents | None
    monthly_credits: CreditAmount | None  # none: not decided yet
    carry_over: bool  # unused credits stay when the next month begins
    features: list[Feature]
    available: bool  # can be started for a company


class PlanOut(BaseModel):
    key: str
    name: str
    description: str
    monthly_cents: int | None
    setup_cents: int | None
    monthly_credits: float | None
    carry_over: bool
    features: list[Feature]
    available: bool
    updated_at: datetime
    companies: int


@staff_router.get("/plans", response_model=list[PlanOut])
async def list_plans(actor: Actor = Depends(get_actor)) -> list[PlanOut]:
    rows = (await _staff_sql(actor, "SELECT * FROM c2c.platform_plans()")).mappings()
    return [PlanOut(**r) for r in rows]


@staff_router.put("/plans/{key}", response_model=PlanOut)
async def save_plan(key: str, body: PlanIn, actor: Actor = Depends(get_actor)) -> PlanOut:
    """For companies that start this plan from now on. Existing customers keep what they agreed."""
    before = next((p for p in await list_plans(actor) if p.key == key), None)
    if before is None:
        raise NotFound("Plan not found")
    values = body.model_dump() | {"features": sorted(set(body.features))}
    await _staff_sql(
        actor,
        "SELECT c2c.platform_plan_save(:key, :name, :description, :monthly_cents, :setup_cents, "
        ":monthly_credits, :carry_over, CAST(:features AS text[]), :available)",
        {"key": key, **values},
    )
    after = next(p for p in await list_plans(actor) if p.key == key)
    old, new = before.model_dump(mode="json"), after.model_dump(mode="json")
    changed = {k: [old[k], new[k]] for k in values if old[k] != new[k]}
    if changed:
        await audit.record(
            actor, "platform.plan.changed", target_type="plan", target_id=key, metadata={"plan": key, **changed}
        )
    await actor.session.commit()
    return after


class PlanStartIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    plan_key: Annotated[str, Field(min_length=2, max_length=40)]
    # Agreed with this company alone; left out: the plan's own.
    monthly_cents: Cents | None = None
    monthly_credits: CreditAmount | None = None
    features: list[Feature] | None = None  # an empty list: none of them
    note: Annotated[str, Field(max_length=300)] = ""


class PlanStartOut(BaseModel):
    applied: bool  # false = this exact request was already recorded (same Idempotency-Key)


@staff_router.post("/orgs/{org_id}/plan", response_model=PlanStartOut)
async def start_plan(
    org_id: uuid.UUID,
    body: PlanStartIn,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=100)],
    actor: Actor = Depends(get_actor),
) -> PlanStartOut:
    """Puts a company on a plan (ending the one it had) and gives the first month's credits."""
    result = await _staff_sql(
        actor,
        "SELECT * FROM c2c.platform_plan_start(:org, :plan, :cents, :credits, :note, :key, CAST(:features AS text[]))",
        {
            "org": org_id,
            "plan": body.plan_key,
            "cents": body.monthly_cents,
            "credits": body.monthly_credits,
            "note": body.note,
            "key": idempotency_key,
            "features": None if body.features is None else sorted(set(body.features)),
        },
    )
    applied = bool(result.mappings().one()["applied"])
    if applied:
        await audit.record(
            actor,
            "platform.plan.started",
            target_type="organization",
            target_id=org_id,
            metadata={k: v for k, v in body.model_dump(mode="json").items() if v is not None and v != ""},
        )
    await actor.session.commit()
    return PlanStartOut(applied=applied)


class PlanFeaturesIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    features: list[Feature]  # the full list this company gets from now on; empty: none of them
    reason: Annotated[str, Field(min_length=3, max_length=300)]


@staff_router.put("/orgs/{org_id}/plan/features", status_code=204)
async def change_features(org_id: uuid.UUID, body: PlanFeaturesIn, actor: Actor = Depends(get_actor)) -> None:
    """Changes only the features of the company's current plan. Price, credits and the month stay as
    they are, and no credits are given (changing the plan itself does that)."""
    new = sorted(set(body.features))
    result = await _staff_sql(
        actor,
        "SELECT c2c.platform_plan_features(:org, CAST(:features AS text[]), :reason)",
        {"org": org_id, "features": new, "reason": body.reason},
    )
    old = result.scalar()
    if old is None:
        raise NotFound("This company has no plan")
    await audit.record(
        actor,
        "platform.plan.features_changed",
        target_type="organization",
        target_id=org_id,
        metadata={"features": [sorted(old), new], "reason": body.reason},
    )
    await actor.session.commit()


class PlanEndIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: Annotated[str, Field(min_length=3, max_length=300)]


@staff_router.post("/orgs/{org_id}/plan/end", status_code=204)
async def end_plan(org_id: uuid.UUID, body: PlanEndIn, actor: Actor = Depends(get_actor)) -> None:
    """Ends a company's plan now. The credits it already has stay."""
    result = await _staff_sql(
        actor, "SELECT c2c.platform_plan_end(:org, :reason)", {"org": org_id, "reason": body.reason}
    )
    name = result.scalar()
    if name is None:
        raise NotFound("This company has no plan")
    await audit.record(
        actor,
        "platform.plan.ended",
        target_type="organization",
        target_id=org_id,
        metadata={"plan": name, "reason": body.reason},
    )
    await actor.session.commit()


class OrgPlanOut(BaseModel):
    """The terms this company agreed, not the plan as it is sold today."""

    plan_name: str
    monthly_cents: int
    monthly_credits: float
    carry_over: bool
    features: list[Feature]
    started_at: datetime
    next_credits_at: datetime


@org_router.get("/plan", response_model=OrgPlanOut | None)
async def get_plan(ctx: OrgContext = Depends(require("billing.read"))) -> OrgPlanOut | None:
    """The company's plan, or null when it has none (it may then use everything)."""
    await ctx.session.execute(text("SELECT c2c.plan_refresh()"))
    result = await ctx.session.execute(
        text(
            "SELECT plan_name, monthly_cents, monthly_credits, carry_over, features, started_at, "
            "started_at + make_interval(months => months_given) AS next_credits_at "
            "FROM c2c.org_plans WHERE org_id = :org AND ended_at IS NULL"
        ),
        {"org": ctx.org_id},
    )
    row = result.mappings().one_or_none()
    await ctx.session.commit()
    return OrgPlanOut(**row) if row is not None else None
