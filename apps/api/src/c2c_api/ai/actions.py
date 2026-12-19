"""Actions an AI employee may ask for, and how an approved one is carried out (backlog E6-3,
spec Part 6.4).

* Level 2 (approval required): changes to the company's records in C2C. They wait for a person
  with ``approvals.decide`` (and the action's own permission) and run in that person's database
  session, so Row Level Security and their permissions still apply.
* Level 3 (restricted): payments, bank transfers, tax and legal submissions, payroll payouts. They
  are recorded so the person can see what was asked, and C2C never carries them out.

Level 1 work (analysis, drafts, calculations) needs no approval and never comes here.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, get_args

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.db.models import ApprovalRequest, Deliverable, Project, ServiceRequest
from c2c_api.modules.business.router import DeliverableStatus, ProjectStatus, RequestStatus


@dataclass(frozen=True, slots=True)
class RecordAction:
    label: str
    kind: str  # shown to people: project, deliverable, service request
    model: Any
    statuses: tuple[str, ...]
    permission: str = "business.write"
    level: int = 2

    @property
    def name_column(self) -> Any:
        return self.model.name if self.model is Project else self.model.title


RECORD_ACTIONS: dict[str, RecordAction] = {
    "project.update_status": RecordAction("Change a project's status", "project", Project, get_args(ProjectStatus)),
    "deliverable.update_status": RecordAction(
        "Change a deliverable's status", "deliverable", Deliverable, get_args(DeliverableStatus)
    ),
    "service_request.update_status": RecordAction(
        "Change a service request's status", "service request", ServiceRequest, get_args(RequestStatus)
    ),
}

RESTRICTED: dict[str, str] = {
    "payment.send": "Send a payment",
    "bank.transfer": "Make a bank transfer",
    "tax.submit": "Submit a tax return or filing",
    "legal.submit": "Make a legal submission",
    "payroll.disburse": "Pay out payroll",
}


def level_of(action_type: str) -> int | None:
    if action_type in RECORD_ACTIONS:
        return RECORD_ACTIONS[action_type].level
    return 3 if action_type in RESTRICTED else None


def label_of(action_type: str) -> str:
    if action_type in RECORD_ACTIONS:
        return RECORD_ACTIONS[action_type].label
    return RESTRICTED.get(action_type, action_type)


class ActionInputError(ValueError):
    """The action cannot be requested as given; the message says why."""


async def find_record(session: AsyncSession, org_id: uuid.UUID, action: RecordAction, name: str) -> Any:
    """The one record with this name or title (case ignored) in the organisation."""
    rows = (
        (
            await session.execute(
                select(action.model)
                .where(action.model.org_id == org_id, func.lower(action.name_column) == name.strip().lower())
                .limit(2)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        raise ActionInputError(f"there is no {action.kind} called '{name.strip()[:100]}'")
    if len(rows) > 1:
        raise ActionInputError(f"several {action.kind}s are called '{name.strip()[:100]}'; ask which one")
    return rows[0]


async def execute(session: AsyncSession, request: ApprovalRequest) -> tuple[bool, str]:
    """Carries out an approved level-2 action in the approver's session. Returns (done, result)."""
    action = RECORD_ACTIONS.get(request.action_type)
    if action is None:  # restricted or unknown actions are never carried out
        return False, "C2C does not carry out this kind of action."
    p = request.payload
    record = (
        await session.execute(
            select(action.model)
            .where(action.model.id == uuid.UUID(str(p.get("record_id"))), action.model.org_id == request.org_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    name = str(p.get("record_name", ""))[:100]
    if record is None:
        return False, f"The {action.kind} '{name}' no longer exists or you may not change it. Nothing was changed."
    if record.status != p.get("from_status"):
        return False, (
            f"The {action.kind} '{name}' changed in the meantime (its status is now {record.status})."
            " Nothing was changed."
        )
    record.status = p["to_status"]
    await session.flush()
    return True, f"The {action.kind} '{name}' changed from {p['from_status']} to {p['to_status']}."
