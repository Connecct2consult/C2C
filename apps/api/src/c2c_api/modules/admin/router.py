"""Platform administration, first part (Phase 3 step 5, backlog E9-3; spec Part 12).

  * GET /v1/platform/admin/users  - user accounts, metadata only (platform.users.manage).
  * GET /v1/platform/admin/health - live checks of the database, Redis and credit balances
                                     (each wallet against its ledger, E8-7) plus a few totals
                                     (platform.audit.read).
Both need a two-factor session; listing users is written to the staff activity log.
  * GET /v1/platform/admin/switches - which parts of C2C are on, read only (platform.audit.read).
  * GET /v1/platform/admin/jobs     - the AI request queue: ids, company, status, times and failure
                                     kind, never the request's text or answer (platform.audit.read).
Integrations arrive with Phase 9.
"""

import time
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text

from c2c_api.core import audit, virus_scan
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
    users = list(rows)
    needle = (q or "").strip().casefold()
    if needle:
        users = [u for u in users if needle in u["email"].casefold() or needle in (u["display_name"] or "").casefold()]
    if staff_only:
        users = [u for u in users if u["platform_role"]]
    page = [UserEntry(**u) for u in users[offset : offset + limit]]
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


# ---------- switches (E9-3): what is on, read only ----------
class Switch(BaseModel):
    """One setting that turns a part of C2C on or off. Only whether it is on, never a key."""

    key: str
    name: str
    on: bool
    detail: str = ""  # a non-secret value such as the provider's name or a number


class Switches(BaseModel):
    environment: str
    items: list[Switch]
    note: str


@router.get("/switches", response_model=Switches)
async def switches(actor: Actor = Depends(health_reader)) -> Switches:
    """The current state of C2C's switches, as the server runs now. They change only through the
    server's settings (and a restart), never from here."""
    s = get_settings()
    # While ai_backups_for_all is on (D-09), the backups serve every company, not only made-up ones.
    who = "every company, while backups for all is on" if s.ai_backups_for_all else "made-up data only"
    items = [
        Switch(key="ai_provider", name="AI provider", on=s.ai_provider != "fake", detail=s.ai_provider),
        Switch(
            key="ai_daily_unit_limit",
            name="Own daily stop at the free AI allowance",
            on=s.ai_daily_unit_limit > 0,
            detail=f"{s.ai_daily_unit_limit:g} units a day" if s.ai_daily_unit_limit > 0 else "no stop",
        ),
        Switch(key="nvidia", name=f"NVIDIA backup ({who})", on=s.nvidia_api_key is not None),
        Switch(key="cerebras", name=f"Cerebras backup ({who})", on=s.cerebras_api_key is not None),
        Switch(key="groq", name=f"Groq backup ({who})", on=s.groq_api_key is not None),
        Switch(
            key="ai_backups_for_all",
            name="Backups for every company (must be off before the first real client)",
            on=s.ai_backups_for_all,
        ),
        Switch(key="files", name="File storage", on=s.supabase_secret_key is not None),
        Switch(
            key="virus_scanner",
            name="Our own virus scanner for files (off: only made-up companies may upload)",
            on=virus_scan.own_scanner(),
        ),
        Switch(
            key="virus_scanner_outside",
            name="Cloudmersive virus scan (outside service, made-up companies only)",
            on=s.cloudmersive_api_key is not None,
        ),
        Switch(key="rate_limits", name="Rate limits (Redis)", on=s.redis_url is not None),
        Switch(key="cal_webhook", name="Consultation bookings (Cal)", on=s.cal_webhook_secret is not None),
    ]
    return Switches(
        environment=s.environment,
        items=items,
        note="Read only. A switch changes in the server's settings, followed by a restart.",
    )


# ---------- jobs (E9-3): the AI request queue, no client text ----------
JOB_LIMIT = 500  # the most platform_ai_runs returns (migration 0017), newest first
STUCK_MARGIN_SECONDS = 120  # past the per-request time limit, a running request is stuck


class Job(BaseModel):
    """An AI request as a job: ids, company, status, times and failure kind. Never its text, title,
    file names or answer (those stay with the person who asked)."""

    task_id: uuid.UUID
    org_id: uuid.UUID
    org_name: str
    status: str
    failure_kind: str | None
    attempts: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class JobsSummary(BaseModel):
    checked_at: datetime
    counts: dict[str, int]  # requests not finished, by status
    # Statuses whose list reached JOB_LIMIT: their count means "500 or more", and for queued the
    # oldest is unknown (the function returns the newest first), so oldest_queued_at is null.
    at_least: list[str]
    oldest_queued_at: datetime | None
    stuck_after_seconds: int
    stuck: list[Job]  # running longer than the time limit allows
    waiting: list[Job]  # queued, oldest first (at most 20)
    failed_24h: dict[str, int]  # by failure kind
    recent_failures: list[Job]  # at most 20, newest first


async def _runs(actor: Actor, status: str, days: int) -> list[Job]:
    rows = await actor.session.execute(
        text("SELECT * FROM c2c.platform_ai_runs(:days, :status, NULL, NULL, NULL, :limit)"),
        {"days": days, "status": status, "limit": JOB_LIMIT},
    )
    return [Job(**{k: r[k] for k in Job.model_fields}) for r in rows.mappings()]


@router.get("/jobs", response_model=JobsSummary)
async def jobs(actor: Actor = Depends(health_reader)) -> JobsSummary:
    """The queue of AI requests: what waits, what runs too long, what failed in the last day."""
    now = (await actor.session.execute(text("SELECT now()"))).scalar_one()
    queued = await _runs(actor, "queued", 366)
    running = await _runs(actor, "running", 366)
    needs_input = await _runs(actor, "needs_input", 366)
    failed = await _runs(actor, "failed", 1)
    limit = int(get_settings().ai_task_max_seconds) + STUCK_MARGIN_SECONDS
    stuck = [j for j in running if (now - (j.started_at or j.created_at)).total_seconds() > limit]
    kinds: dict[str, int] = {}
    for j in failed:
        kinds[j.failure_kind or "internal"] = kinds.get(j.failure_kind or "internal", 0) + 1
    waiting = sorted(queued, key=lambda j: j.created_at)
    lists = {"queued": queued, "running": running, "needs_input": needs_input, "failed": failed}
    at_least = [k for k, v in lists.items() if len(v) >= JOB_LIMIT]
    return JobsSummary(
        checked_at=now,
        counts={"queued": len(queued), "running": len(running), "needs_input": len(needs_input)},
        at_least=at_least,
        oldest_queued_at=waiting[0].created_at if waiting and "queued" not in at_least else None,
        stuck_after_seconds=limit,
        stuck=stuck,
        waiting=waiting[:20],
        failed_24h=dict(sorted(kinds.items())),
        recent_failures=failed[:20],
    )
