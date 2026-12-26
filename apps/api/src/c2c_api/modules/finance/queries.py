"""Totals of a company's financial records (migration 0042), shared by the API and the AI tool.

The database does every sum, in exact numbers (numeric), and always per currency: amounts in
different currencies are never added together, because C2C has no exchange rates. The caller's
own session is used, so Row Level Security (``finance.records.read``) applies to every query.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Date, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.db.models import FinancialRecord

ZERO = Decimal("0.00")


@dataclass(frozen=True, slots=True)
class MonthTotal:
    month: date  # first day of the month (for a whole period: its first day)
    currency: str
    income: Decimal
    expense: Decimal
    count: int

    @property
    def net(self) -> Decimal:
        return self.income - self.expense


@dataclass(frozen=True, slots=True)
class CategoryTotal:
    kind: str
    category: str
    currency: str
    total: Decimal
    count: int


def _sum(kind: str) -> ColumnElement[Any]:
    amount = case((FinancialRecord.kind == kind, FinancialRecord.amount), else_=None)
    return func.coalesce(func.sum(amount), ZERO)


def _period(org_id: UUID, start: date, end: date) -> list[ColumnElement[bool]]:
    return [FinancialRecord.org_id == org_id, FinancialRecord.entry_date >= start, FinancialRecord.entry_date <= end]


async def monthly(session: AsyncSession, org_id: UUID, start: date, end: date) -> list[MonthTotal]:
    """Income, expenses and how many records, per month and currency, oldest month first."""
    month = cast(func.date_trunc("month", FinancialRecord.entry_date), Date).label("month")
    rows = await session.execute(
        select(month, FinancialRecord.currency, _sum("income"), _sum("expense"), func.count())
        .where(*_period(org_id, start, end))
        .group_by(month, FinancialRecord.currency)
        .order_by(month, FinancialRecord.currency)
    )
    return [MonthTotal(m, c, i, e, n) for m, c, i, e, n in rows.all()]


async def overall(session: AsyncSession, org_id: UUID, start: date, end: date) -> list[MonthTotal]:
    """The whole period's totals per currency."""
    rows = await session.execute(
        select(FinancialRecord.currency, _sum("income"), _sum("expense"), func.count())
        .where(*_period(org_id, start, end))
        .group_by(FinancialRecord.currency)
        .order_by(FinancialRecord.currency)
    )
    return [MonthTotal(start, c, i, e, n) for c, i, e, n in rows.all()]


async def by_category(
    session: AsyncSession, org_id: UUID, start: date, end: date, kind: str | None = None, limit: int = 50
) -> list[CategoryTotal]:
    """Totals per income or expense category and currency, largest first: at most ``limit`` for each
    kind and currency, so many expense categories never push every income category out."""
    where = _period(org_id, start, end)
    if kind:
        where.append(FinancialRecord.kind == kind)
    total = func.sum(FinancialRecord.amount)
    rank = func.row_number().over(
        partition_by=(FinancialRecord.kind, FinancialRecord.currency),
        order_by=(total.desc(), FinancialRecord.category),
    )
    grouped = (
        select(
            FinancialRecord.kind,
            FinancialRecord.category,
            FinancialRecord.currency,
            total.label("total"),
            func.count().label("n"),
            rank.label("rank"),
        )
        .where(*where)
        .group_by(FinancialRecord.kind, FinancialRecord.category, FinancialRecord.currency)
        .subquery()
    )
    rows = await session.execute(
        select(grouped.c.kind, grouped.c.category, grouped.c.currency, grouped.c.total, grouped.c.n)
        .where(grouped.c.rank <= limit)
        .order_by(grouped.c.kind, grouped.c.currency, grouped.c.total.desc(), grouped.c.category)
    )
    return [CategoryTotal(k, c, cur, t, n) for k, c, cur, t, n in rows.all()]
