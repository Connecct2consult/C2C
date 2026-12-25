"""AI credits (backlog E2-7; spec Part 12 "Credit engine"; tables and rules in migration 0013).

How a request is charged:

1. When it is created (or tried again) it sets credits aside (``reserve``). If too few are
   available it is refused before any AI call is made.
2. When it ends (completed, needs input or failed) it is settled: charged for the work of its
   finished steps, minus what it was already charged, and whatever it still had set aside is
   freed. Work of a step that failed is not charged; when that step is tried again and finishes,
   its measured usage is charged once.

Cost is never "one request = one credit": it is the provider's measured units (which reflect the
model and the tokens used) divided by ``AI_UNITS_PER_CREDIT``, plus ``AI_CREDITS_PER_TOOL_CALL`` for
each tool used. Every reservation and charge has an idempotency key, so a retry, a crash halfway
or a second settle can never charge twice. The database checks who may do what.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.core.config import get_settings
from c2c_api.core.errors import AppError
from c2c_api.db.models import CreditWallet, TaskStep

THOUSANDTH = Decimal("0.001")


class NotEnoughCredits(AppError):
    status_code = 402
    code = "credits_insufficient"


@dataclass(frozen=True, slots=True)
class Rates:
    units_per_credit: Decimal
    per_tool_call: Decimal

    @classmethod
    def current(cls) -> Rates:
        s = get_settings()
        return cls(Decimal(str(s.ai_units_per_credit)), Decimal(str(s.ai_credits_per_tool_call)))

    def as_dict(self) -> dict[str, str]:
        return {"units_per_credit": str(self.units_per_credit), "per_tool_call": str(self.per_tool_call)}


def price(units: Decimal | float, tool_calls: int, rates: Rates) -> Decimal:
    """Credits for measured usage, rounded to 0.001."""
    credits = Decimal(str(units)) / rates.units_per_credit + rates.per_tool_call * tool_calls
    return max(credits, Decimal(0)).quantize(THOUSANDTH, ROUND_HALF_UP)


def task_price(steps: Iterable[TaskStep], rates: Rates) -> Decimal:
    """What a task's finished steps cost. Unfinished or failed steps are not charged."""
    done = [s for s in steps if s.status == "completed"]
    return price(sum((s.units for s in done), Decimal(0)), sum(s.tool_calls for s in done), rates)


async def reserve(session: AsyncSession, task_id: uuid.UUID, attempt: int) -> Decimal:
    """Sets credits aside for one run of a task. Raises NotEnoughCredits when too few are left.
    The session must carry the task creator's user and organisation."""
    s = get_settings()
    try:
        amount = (
            await session.execute(
                text("SELECT c2c.credit_reserve_task(:task, :amount, :min, :key)"),
                {
                    "task": task_id,
                    "amount": Decimal(str(s.ai_task_reserve_credits)),
                    "min": Decimal(str(s.ai_task_min_credits)),
                    "key": f"task:{task_id}:reserve:{attempt}",
                },
            )
        ).scalar_one()
    except DBAPIError as exc:
        if "credits_insufficient" in str(exc.orig):
            raise NotEnoughCredits("Your company has run out of AI credits. Please contact C2C to add more.") from exc
        raise
    return Decimal(amount)


async def settle(
    session: AsyncSession, task_id: uuid.UUID, attempt: int, total: Decimal, details: dict[str, Any]
) -> Decimal:
    """Charges a task up to ``total`` and frees what it still has set aside. Returns what this
    call charged (0 when it was already charged)."""
    charged = (
        await session.execute(
            text("SELECT c2c.credit_settle_task(:task, :total, :key, CAST(:details AS jsonb))"),
            {
                "task": task_id,
                "total": total,
                "key": f"task:{task_id}:settle:{attempt}",
                "details": json.dumps(details),
            },
        )
    ).scalar_one()
    return Decimal(charged)


async def task_budget(session: AsyncSession, task_id: uuid.UUID) -> Decimal:
    """What this task may cost in total right now: charged on earlier attempts plus set aside for
    this one (migration 0025). The session must carry the task creator's user and organisation."""
    value = (await session.execute(text("SELECT c2c.credit_task_budget(:task)"), {"task": task_id})).scalar_one()
    return Decimal(value)


async def unusable_units(session: AsyncSession, task_id: uuid.UUID) -> Decimal:
    """Units this task used for answers that could not be used (migration 0032)."""
    value = (await session.execute(text("SELECT c2c.task_unusable_units(:task)"), {"task": task_id})).scalar_one()
    return Decimal(value)


async def wallet(session: AsyncSession, org_id: uuid.UUID) -> CreditWallet | None:
    return (await session.execute(select(CreditWallet).where(CreditWallet.org_id == org_id))).scalar_one_or_none()
