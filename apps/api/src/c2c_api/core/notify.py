"""Creates in-app notifications through the database functions from migration 0010.

The database picks the recipients (members or staff holding a permission, never the person who
caused the event, minus anyone who switched that kind off). A notification is a side effect: if
it cannot be written, the action itself still succeeds and the failure is logged.
"""

from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import TextClause, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger(__name__)

_ORG = text(
    "SELECT c2c.notify_org(:org, CAST(:kind AS c2c.notification_kind), :perm, :entity, :subject, :detail, :only)"
)
_STAFF = text("SELECT c2c.notify_staff(CAST(:kind AS c2c.notification_kind), :perm, :entity, :only)")


async def org(
    session: AsyncSession,
    org_id: UUID,
    kind: str,
    *,
    permission: str,
    entity_id: UUID | None = None,
    subject: str | None = None,
    detail: str | None = None,
    only_user: UUID | None = None,
) -> None:
    """Tell the members of the current organisation who hold `permission`."""
    params = {
        "org": org_id,
        "kind": kind,
        "perm": permission,
        "entity": entity_id,
        "subject": subject,
        "detail": detail,
        "only": only_user,
    }
    await _run(session, _ORG, params, kind)


async def staff(
    session: AsyncSession, kind: str, *, permission: str, entity_id: UUID | None = None, only_user: UUID | None = None
) -> None:
    """Tell the C2C staff who hold the platform `permission`. Carries no names, only a link."""
    await _run(session, _STAFF, {"kind": kind, "perm": permission, "entity": entity_id, "only": only_user}, kind)


async def _run(session: AsyncSession, stmt: TextClause, params: dict[str, Any], kind: str) -> None:
    try:
        async with session.begin_nested():  # a failure here must not undo the action itself
            await session.execute(stmt, params)
    except DBAPIError as exc:
        log.warning("notification_failed", kind=kind, error=type(exc.orig).__name__ if exc.orig else "DBAPIError")
