"""Tools AI employees may ask the system to run (spec Part 6.2, backlog E5-6 v0).

A tool runs only if (1) it exists, (2) it is on the asking agent's allow-list in the registry and
(3) the person who created the task holds the tool's permission in their organisation. Anything
else is refused and recorded on the task. Tools read through the creator's own database session,
so Row Level Security still limits them to what that person may see. No tool here changes data
or contacts anyone (execution level 1, spec Part 6.4).
"""

from __future__ import annotations

import ast
import json
import operator
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.db.models import Client, Deliverable, Project, ServiceRequest


@dataclass(frozen=True, slots=True)
class ToolContext:
    session: AsyncSession  # carries the task creator's user and organisation context
    org_id: UUID


@dataclass(frozen=True, slots=True)
class Tool:
    name: str
    description: str  # shown to the model
    permission: str | None  # organisation permission the task creator must hold
    run: Callable[[ToolContext, str], Awaitable[str]]


class ToolInputError(ValueError):
    """The model gave the tool an input it cannot use; the model is told and may try again."""


# ---------- calc.evaluate ----------
_OPS: dict[type, Callable[..., Decimal]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _eval(node: ast.AST) -> Decimal:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool):
        return Decimal(str(node.value))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 12 or right != right.to_integral_value()):
            raise ToolInputError("powers are limited to whole numbers up to 12")
        if isinstance(node.op, ast.Div | ast.Mod) and right == 0:
            raise ToolInputError("division by zero")
        return _OPS[type(node.op)](left, right)
    raise ToolInputError("only numbers, + - * / % ** and brackets are allowed")


async def _calc(_: ToolContext, expression: str) -> str:
    expression = expression.replace(",", "").strip()
    if not expression or len(expression) > 300:
        raise ToolInputError("give one arithmetic expression of at most 300 characters")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ToolInputError("not a valid arithmetic expression") from exc
    value = _eval(tree)
    if abs(value) > Decimal("1e18"):
        raise ToolInputError("result too large")
    return format(value.quantize(Decimal("0.0001")).normalize(), "f")


# ---------- business.summary ----------
async def _business_summary(ctx: ToolContext, _: str) -> str:
    async def by_status(model: Any) -> dict[str, int]:
        rows = await ctx.session.execute(
            select(model.status, func.count()).where(model.org_id == ctx.org_id).group_by(model.status)
        )
        return {s: n for s, n in rows.all()}

    return json.dumps(
        {
            "note": "Counts of this organisation's records in C2C, by status, right now.",
            "clients": await by_status(Client),
            "projects": await by_status(Project),
            "service_requests": await by_status(ServiceRequest),
            "deliverables": await by_status(Deliverable),
        }
    )


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool(
            "calc.evaluate",
            "Exact arithmetic. Input: one expression, e.g. (12500 - 9800) / 9800 * 100",
            None,
            _calc,
        ),
        Tool(
            "business.summary",
            "Counts of the company's clients, projects, service requests and deliverables in C2C by"
            " status. Input: leave empty.",
            "business.read",
            _business_summary,
        ),
    )
}


async def has_permission(session: AsyncSession, org_id: UUID, permission: str) -> bool:
    row = await session.execute(text("SELECT c2c.has_org_permission(:org, :perm)"), {"org": org_id, "perm": permission})
    return bool(row.scalar())
