"""Approvals of AI actions (E6-3) against a real PostgreSQL: an AI employee asks for a record change
(level 2) and notes a payment (level 3); nothing changes until a person with approvals.decide
approves, and then it is carried out in their session; restricted actions can never be decided;
the person who asked cannot approve their own action unless the company's policy allows it; a
record changed in the meantime is not overwritten; decisions are kept and audited; the database
refuses the same things directly. Synthetic data."""

import uuid
from collections.abc import Sequence
from typing import Any

import asyncpg
import pytest

from c2c_api.ai.providers import Message
from tests.conftest import TestUser
from tests.test_business_db import _join, _org
from tests.test_credits_db import _as
from tests.test_tasks_db import _act, _create, _get, _phase, _plan, _use

pytestmark = pytest.mark.db

script: list[str] = []


def _propose(**data: str) -> str:
    import json

    return _act("tool", "actions.propose", json.dumps(data))


def _responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
    phase = _phase(schema)
    if phase == "plan":
        return _plan("business_analyst")
    if phase == "act":
        return script.pop(0) if script else _act("final", answer="## Summary\nWaiting for approval.")
    return "The change is waiting for your approval.\n\nPrepared by Business Analyst AI"


async def _run(client, user: TestUser, org: str, *actions: str) -> dict:  # type: ignore[no-untyped-def, type-arg]
    script[:] = [*actions, _act("final", answer="## Summary\nWaiting for approval.")]
    return await _get(client, user, org, (await _create(client, user, org))["id"])  # type: ignore[no-any-return]


async def test_approvals(client, monkeypatch, admin_conn, app_conn) -> None:  # type: ignore[no-untyped-def]
    _use(monkeypatch, _responder)
    tools_before = await admin_conn.fetchval("SELECT allowed_tools FROM c2c.agents WHERE key = 'business_analyst'")
    await admin_conn.execute(
        "UPDATE c2c.agents SET allowed_tools = allowed_tools || '{actions.propose}', max_tool_calls = 3"
        " WHERE key = 'business_analyst'"
    )
    try:
        await _scenario(client, admin_conn, app_conn)
    finally:
        await admin_conn.execute(
            "UPDATE c2c.agents SET allowed_tools = $1, max_tool_calls = 3 WHERE key = 'business_analyst'",
            tools_before,
        )


async def _scenario(client, admin_conn, app_conn) -> None:  # type: ignore[no-untyped-def]
    owner, manager = TestUser("appr-owner"), TestUser("appr-manager")
    employee, outsider = TestUser("appr-emp"), TestUser("appr-out")
    org = await _org(client, owner, "Approvals Co")
    await _join(client, owner, org, manager, "finance_manager")
    await _join(client, owner, org, employee, "standard_employee")
    await _org(client, outsider, "Other Approvals Co")
    v1 = f"/v1/orgs/{org}"
    base = f"{v1}/approvals"
    pr = (
        await client.post(f"{v1}/projects", json={"name": "Audit 2026", "status": "active"}, headers=owner.headers)
    ).json()
    r = await client.post(
        f"{v1}/deliverables", json={"project_id": pr["id"], "title": "Q3 board pack"}, headers=owner.headers
    )
    dl = r.json()

    async def project_status() -> str:
        return (await client.get(f"{v1}/projects/{pr['id']}", headers=owner.headers)).json()["status"]  # type: ignore[no-any-return]

    # 1. The employee's request: one change for approval, one restricted payment, one bad input.
    task = await _run(
        client, employee, org,
        _propose(action="project.update_status", record="audit 2026", status="completed", reason="All done"),
        _propose(action="payment.send", details="Pay supplier PKR 50,000"),
        _propose(action="project.update_status", record="Audit 2026", status="finished"),
    )  # fmt: skip
    assert task["status"] == "completed", task
    types = [e["type"] for e in task["events"]]
    assert "approval.requested" in types and "approval.restricted" in types and "tool.error" in types
    assert await project_status() == "active"  # nothing changed yet

    mine = (await client.get(base, headers=employee.headers)).json()
    assert sorted((a["status"], a["level"]) for a in mine) == [("pending", 2), ("restricted", 3)]
    assert all(a["requested_by_me"] and not a["can_decide"] for a in mine)
    by_task = (await client.get(f"{base}?task_id={task['id']}", headers=employee.headers)).json()
    assert {a["id"] for a in by_task} == {a["id"] for a in mine}
    other = (await client.get(f"{base}?task_id={uuid.uuid4()}", headers=employee.headers)).json()
    assert other == []
    pending = next(a for a in mine if a["status"] == "pending")
    restricted = next(a for a in mine if a["status"] == "restricted")
    assert pending["summary"] == "Change project 'Audit 2026' from active to completed"
    assert (pending["agent_name"], pending["agent_title"], pending["agent_face"]) == (
        "Maya",
        "Business Analyst AI",
        "maya",
    )

    # Who may see and decide.
    assert (
        await client.post(f"{base}/{pending['id']}/decide", json={"decision": "approved"}, headers=employee.headers)
    ).status_code == 403
    assert (await client.get(f"{base}/{pending['id']}", headers=outsider.headers)).status_code == 404
    listed = (await client.get(base, headers=manager.headers)).json()
    assert {a["id"] for a in listed} == {pending["id"], restricted["id"]}
    assert next(a for a in listed if a["id"] == pending["id"])["can_decide"] is True
    assert (
        await client.post(f"{base}/{restricted['id']}/decide", json={"decision": "approved"}, headers=owner.headers)
    ).status_code == 409

    # 2. Approved by the manager: carried out at once, in their session.
    r = await client.post(
        f"{base}/{pending['id']}/decide", json={"decision": "approved", "comment": "Yes"}, headers=manager.headers
    )
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "executed" and "changed from active to completed" in done["execution_result"]
    assert [(d["decision"], d["comment"]) for d in done["decisions"]] == [("approved", "Yes")]
    assert "record_id" not in done["details"]
    assert await project_status() == "completed"
    assert (
        await client.post(f"{base}/{pending['id']}/decide", json={"decision": "rejected"}, headers=owner.headers)
    ).status_code == 409

    # Notifications: approvers heard about the request, the person who asked about the decision.
    async def notes(user: TestUser, kind: str) -> list[tuple[str, str | None]]:
        rows = await admin_conn.fetch(
            "SELECT n.subject, n.detail FROM c2c.notifications n JOIN c2c.users u ON u.id = n.user_id"
            " WHERE u.email = $1 AND n.kind = $2 AND n.org_id = $3 ORDER BY n.created_at",
            user.email, kind, uuid.UUID(org),
        )  # fmt: skip
        return [(r["subject"], r["detail"]) for r in rows]

    asked = "Change project 'Audit 2026' from active to completed"
    assert await notes(owner, "approval.requested") == [(asked, None)]
    assert await notes(manager, "approval.requested") == [(asked, None)]
    # Each person reads which AI employee asked, by the name their company gave it (0043).
    seen = (await client.get("/v1/me/notifications", headers=manager.headers)).json()["items"]
    who = [(n["agent_name"], n["agent_title"], n["agent_face"]) for n in seen if n["kind"] == "approval.requested"]
    assert who == [("Maya", "Business Analyst AI", "maya")]
    assert await notes(employee, "approval.requested") == []  # the person who asked, and no approval rights
    assert await notes(employee, "approval.decided") == [(asked, "executed")]
    assert await notes(owner, "approval.decided") == []

    # 3. Own request: refused unless the company's policy allows it for that action.
    task = await _run(
        client, owner, org, _propose(action="deliverable.update_status", record="Q3 board pack", status="delivered")
    )
    own = next(
        a for a in (await client.get(f"{base}?status=pending", headers=owner.headers)).json() if a["requested_by_me"]
    )
    assert own["can_decide"] is False
    assert (
        await client.post(f"{base}/{own['id']}/decide", json={"decision": "approved"}, headers=owner.headers)
    ).status_code == 403
    assert (
        await client.put(
            f"{base}/policies/deliverable.update_status", json={"allow_self_approval": True}, headers=employee.headers
        )
    ).status_code == 403
    assert (
        await client.put(f"{base}/policies/payment.send", json={"allow_self_approval": True}, headers=owner.headers)
    ).status_code == 409
    r = await client.put(
        f"{base}/policies/deliverable.update_status", json={"allow_self_approval": True}, headers=owner.headers
    )
    assert r.status_code == 200 and r.json()["allow_self_approval"] is True
    policies = {p["action_type"]: p for p in (await client.get(f"{base}/policies", headers=employee.headers)).json()}
    assert policies["deliverable.update_status"]["allow_self_approval"] is True
    assert policies["payment.send"]["level"] == 3 and policies["project.update_status"]["allow_self_approval"] is False
    r = await client.post(f"{base}/{own['id']}/decide", json={"decision": "approved"}, headers=owner.headers)
    assert r.json()["status"] == "executed"
    deliverable = (await client.get(f"{v1}/deliverables/{dl['id']}", headers=owner.headers)).json()
    assert deliverable["status"] == "delivered"

    # 4. Changed in the meantime: nothing is overwritten.
    await _run(client, employee, org, _propose(action="project.update_status", record="Audit 2026", status="on_hold"))
    stale = next(a for a in (await client.get(f"{base}?status=pending", headers=manager.headers)).json())
    await client.patch(f"{v1}/projects/{pr['id']}", json={"status": "active"}, headers=owner.headers)
    r = await client.post(f"{base}/{stale['id']}/decide", json={"decision": "approved"}, headers=manager.headers)
    assert r.json()["status"] == "failed" and "Nothing was changed" in r.json()["execution_result"]
    assert await project_status() == "active"

    # 5. Asking for changes and rejecting.
    await _run(client, employee, org, _propose(action="project.update_status", record="Audit 2026", status="cancelled"))
    ask = next(a for a in (await client.get(f"{base}?status=pending", headers=manager.headers)).json())
    r = await client.post(
        f"{base}/{ask['id']}/decide",
        json={"decision": "changes_requested", "comment": "Not yet"},
        headers=manager.headers,
    )
    assert r.json()["status"] == "changes_requested" and await project_status() == "active"

    # 6. The database refuses the same things directly.
    await _run(client, employee, org, _propose(action="project.update_status", record="Audit 2026", status="planned"))
    last = next(a for a in (await client.get(f"{base}?status=pending", headers=manager.headers)).json())
    for user, request_id in ((employee, last["id"]), (manager, restricted["id"])):
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            async with app_conn.transaction():
                await _as(app_conn, user, org)
                await app_conn.execute(
                    "INSERT INTO c2c.approval_decisions (request_id, org_id, decided_by, decision)"
                    " VALUES ($1, $2, c2c.current_user_id(), 'approved')",
                    uuid.UUID(request_id), uuid.UUID(org),
                )  # fmt: skip
    async with app_conn.transaction():
        await _as(app_conn, employee, org)
        changed = await app_conn.execute(
            "UPDATE c2c.approval_requests SET status = 'approved', decided_by = c2c.current_user_id() WHERE id = $1",
            uuid.UUID(last["id"]),
        )
    assert changed == "UPDATE 0"
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        async with app_conn.transaction():
            await _as(app_conn, employee, org)
            await app_conn.execute(
                "UPDATE c2c.approval_requests SET summary = 'changed' WHERE id = $1", uuid.UUID(last["id"])
            )
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        async with app_conn.transaction():
            await _as(app_conn, manager, org)
            await app_conn.execute("DELETE FROM c2c.approval_decisions")

    # 7. Every decision is audited.
    actions = [
        r["action"]
        for r in await admin_conn.fetch(
            "SELECT action FROM c2c.audit_logs WHERE org_id = $1 AND action LIKE 'approval%' ORDER BY id",
            uuid.UUID(org),
        )
    ]
    assert actions.count("approval.decide") == 4 and "approval_policy.update" in actions
