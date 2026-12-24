"""Platform administration, first part (Phase 3 step 5, backlog E9-3; spec Part 12).

  * GET /v1/platform/admin/users  - user accounts, metadata only (platform.users.manage).
  * GET /v1/platform/admin/health - live checks of the database, Redis and credit balances
                                     (each wallet against its ledger, E8-7) plus a few totals
                                     (platform.audit.read).
Both need a two-factor session; listing users is written to the staff activity log.
Agents, models, prompts, credits, plans, feature flags, integrations and job monitoring arrive
with the phases that build those parts (4-8).
"""

import time
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text

from c2c_api.core import audit
from c2c_api.core.config import get_settings
from c2c_api.core.deps import Actor, get_actor, require_mfa
from c2c_api.core.errors import Forbidden
from c2c_api.core.ratelimit import get_redis

router = APIRouter(prefix="/v1/platform/admin", tags=["admin"])


async def _staff(actor: Actor, perm: str) -> Actor:
    require_mfa(actor)  # D-27
    if not (await actor.session.execute(text("SELECT c2c.has_platform_permission(:p)"), {"p": perm})).scalar():
        raise Forbidden(f"Missing permission: {perm}")
    return actor


async def users_admin(actor: Actor = Depends(get_actor)) -> Actor:
    return await _staff(actor, "platform.users.manage")


async def health_reader(actor: Actor = Depends(get_actor)) -> Actor:
    return await _staff(actor, "platform.audit.read")


class UserEntry(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str | None
    created_at: datetime
    deleted_at: datetime | None
    last_sign_in_at: datetime | None
    mfa_enabled: bool
    platform_role: str | None
    org_count: int


class UserPage(BaseModel):
    total: int
    items: list[UserEntry]


class Check(BaseModel):
    name: Literal["database", "redis", "credits"]
    status: Literal["ok", "unavailable", "not_configured", "mismatch"]
    ms: float | None = None


class CreditMismatch(BaseModel):
    """A wallet that does not equal what its ledger adds up to. Staff correct it by hand."""

    org_id: uuid.UUID
    org_name: str
    balance: float
    ledger_balance: float
    reserved: float
    ledger_reserved: float


class SystemHealth(BaseModel):
    checked_at: datetime
    environment: str
    checks: list[Check]
    credit_mismatches: list[CreditMismatch]
    schema_version: str | None
    users: int
    organisations: int
    active_support_grants: int
    audit_entries_24h: int


@router.get("/users", response_model=UserPage)
async def list_users(
    actor: Actor = Depends(users_admin),
    q: str | None = Query(None, max_length=100, description="Part of an email address or name"),
    staff_only: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> UserPage:
    """Newest first. The directory is small (C2C's own users), so it is filtered here."""
    rows = (await actor.session.execute(text("SELECT * FROM c2c.platform_user_directory()"))).mappings()
    users = [UserEntry(**r) for r in rows]
    needle = (q or "").strip().casefold()
    if needle:
        users = [u for u in users if needle in u.email.casefold() or needle in (u.display_name or "").casefold()]
    if staff_only:
        users = [u for u in users if u.platform_role]
    page = users[offset : offset + limit]
    # Ids are not recorded, only how many accounts were shown (audit records ids, never personal data).
    await audit.record(actor, "platform.users.listed", metadata={"count": len(page)})
    await actor.session.commit()
    return UserPage(total=len(users), items=page)


@router.get("/health", response_model=SystemHealth)
async def system_health(actor: Actor = Depends(health_reader)) -> SystemHealth:
    session = actor.session
    started = time.perf_counter()
    status = (await session.execute(text("SELECT now() AS now, * FROM c2c.platform_system_status()"))).mappings().one()
    checks = [Check(name="database", status="ok", ms=round((time.perf_counter() - started) * 1000, 1))]
    redis = get_redis()
    if redis is None:
        checks.append(Check(name="redis", status="not_configured"))
    else:
        started = time.perf_counter()
        try:
            await redis.ping()  # type: ignore[misc]
            checks.append(Check(name="redis", status="ok", ms=round((time.perf_counter() - started) * 1000, 1)))
        except Exception:  # report, don't crash: this panel exists to surface failures
            checks.append(Check(name="redis", status="unavailable"))
    started = time.perf_counter()
    rows = (await session.execute(text("SELECT * FROM c2c.platform_credit_check()"))).mappings()
    mismatches = [CreditMismatch(**r) for r in rows]
    checks.append(
        Check(
            name="credits",
            status="mismatch" if mismatches else "ok",
            ms=round((time.perf_counter() - started) * 1000, 1),
        )
    )
    return SystemHealth(
        checked_at=status["now"],
        environment=get_settings().environment,
        checks=checks,
        credit_mismatches=mismatches,
        schema_version=status["schema_version"],
        users=status["users"],
        organisations=status["organisations"],
        active_support_grants=status["active_support_grants"],
        audit_entries_24h=status["audit_entries_24h"],
    )
