"""Append-only audit trail. The runtime DB role has INSERT/SELECT only on audit_logs."""

import json
from typing import Any
from uuid import UUID

from sqlalchemy import text

from c2c_api.core.deps import Actor

_INSERT = text(
    "INSERT INTO c2c.audit_logs "
    "(org_id, actor_user_id, action, target_type, target_id, metadata, ip, user_agent, request_id) "
    "VALUES (:org_id, :actor, :action, :target_type, :target_id, CAST(:metadata AS jsonb), "
    "CAST(:ip AS inet), :user_agent, :request_id)"
)


async def record(
    actor: Actor,
    action: str,
    *,
    org_id: UUID | None = None,
    target_type: str | None = None,
    target_id: str | UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    request = actor.request
    # Explicit INSERT without RETURNING: RETURNING would require the audit SELECT policy
    # (audit.read), which most actors who generate audit events lack. The identity column fills
    # itself, so the API role needs no sequence privilege.
    await actor.session.execute(
        _INSERT,
        {
            "org_id": org_id,
            "actor": actor.user.id,
            "action": action,
            "target_type": target_type,
            "target_id": str(target_id) if target_id is not None else None,
            "metadata": json.dumps(metadata or {}),
            "ip": request.client.host if request.client else None,
            "user_agent": (request.headers.get("user-agent") or "")[:400] or None,
            "request_id": getattr(request.state, "request_id", None),
        },
    )
