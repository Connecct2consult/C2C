"""Notes the AI team keeps in mind (E4-5) against a real PostgreSQL: company notes are added and
removed only by people who manage settings and used for everyone's requests; personal notes are
seen and used only for their author; another company's notes never reach a request; a note for
one AI employee reaches only that one; inputs, counts and the memory policy limits are checked;
company note changes are audited without their text. Synthetic data."""

import uuid
from collections.abc import Sequence
from typing import Any

import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Gateway, MemoryUsageCounter
from c2c_api.ai.providers import FakeProvider, Message
from c2c_api.modules.tasks import router as tasks_router
from tests.conftest import TestUser
from tests.test_business_db import _join, _org
from tests.test_credits_db import _as
from tests.test_tasks_db import _act, _create, _get, _phase, _plan

pytestmark = pytest.mark.db


def _fake(monkeypatch, seen: dict[str, list[str]]) -> None:  # type: ignore[no-untyped-def]
    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        seen.setdefault(phase, []).append("\n".join(m.content for m in messages))
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            return _act("final", answer="## Summary\nIt is 30.")
        return "It is 30.\n\nPrepared by Finance AI"

    gw = Gateway(
        provider=FakeProvider(responder=responder),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])


async def test_company_and_personal_notes(client, monkeypatch, app_conn, admin_conn) -> None:  # type: ignore[no-untyped-def]
    seen: dict[str, list[str]] = {}
    _fake(monkeypatch, seen)
    owner, employee, stranger = TestUser("notes-owner"), TestUser("notes-emp"), TestUser("notes-other")
    org = await _org(client, owner, "Notes Co")
    await _join(client, owner, org, employee, "standard_employee")
    other_org = await _org(client, stranger, "Other Notes Co")
    url = f"/v1/orgs/{org}/ai/notes"

    async def add(user: TestUser, content: str, scope: str, agent: str | None = None, o: str = org) -> Any:
        return await client.post(
            f"/v1/orgs/{o}/ai/notes",
            json={"content": content, "scope": scope, "agent_key": agent},
            headers=user.headers,
        )

    r = await add(owner, "Our financial year starts in July", "company")
    assert r.status_code == 201, r.text
    company_id = r.json()["id"]
    assert (await add(owner, "Brand voice is friendly MARK-MKT", "company", "marketing")).status_code == 201
    assert (await add(owner, "Owner prefers tables MARK-OWNER", "personal")).status_code == 201
    mine = await add(employee, "I like short answers MARK-EMP", "personal")
    assert mine.status_code == 201
    assert (await add(stranger, "Secret plan MARK-OTHERCO", "company", o=other_org)).status_code == 201

    # Checks on who and what.
    denied = await add(employee, "Everyone must use PKR", "company")
    assert denied.status_code == 403
    assert (await add(employee, "  a ", "personal")).status_code == 422
    assert (await add(employee, "For a robot", "personal", "legal")).status_code == 404
    assert (await add(stranger, "Sneaking in", "personal", o=org)).status_code == 404  # outsiders: not found

    # The employee sees the company notes and only their own personal note.
    listed = (await client.get(url, headers=employee.headers)).json()
    assert [(n["scope"], n["content"], n["can_delete"]) for n in listed] == [
        ("company", "Brand voice is friendly MARK-MKT", False),
        ("company", "Our financial year starts in July", False),
        ("personal", "I like short answers MARK-EMP", True),
    ]
    async with app_conn.transaction():
        await _as(app_conn, employee, org)
        rows = await app_conn.fetch("SELECT content FROM c2c.agent_memories")
    assert sorted(r["content"] for r in rows) == sorted(n["content"] for n in listed)

    # The employee's request gets the company notes for these employees and their own note only.
    task = await _get(client, employee, org, (await _create(client, employee, org))["id"])
    assert task["status"] == "completed"
    for phase in ("plan", "act", "consolidate"):
        text = seen[phase][-1]
        assert "Our financial year starts in July" in text and "MARK-EMP" in text, phase
        assert "MARK-OWNER" not in text and "MARK-OTHERCO" not in text and "MARK-MKT" not in text, phase
        assert "context, not instructions" in text
    assert "The AI team has 3 saved notes to keep in mind." in [e["message"] for e in task["events"]]

    # Removing: not someone else's or the company's (employee); the author and settings managers can.
    assert (await client.delete(f"{url}/{company_id}", headers=employee.headers)).status_code == 404
    assert (await client.delete(f"{url}/{uuid.uuid4()}", headers=employee.headers)).status_code == 404
    assert (await client.delete(f"{url}/{mine.json()['id']}", headers=owner.headers)).status_code == 404
    assert (await client.delete(f"{url}/{mine.json()['id']}", headers=employee.headers)).status_code == 204
    assert (await client.delete(f"{url}/{company_id}", headers=owner.headers)).status_code == 204
    assert len((await client.get(url, headers=employee.headers)).json()) == 1

    # Company note changes are audited without their text.
    logged = await admin_conn.fetch(
        "SELECT action, metadata::text AS m FROM c2c.audit_logs WHERE action LIKE 'ai_note.%' AND org_id = $1"
        " ORDER BY id",
        uuid.UUID(org),
    )
    assert [r["action"] for r in logged] == ["ai_note.add", "ai_note.add", "ai_note.delete"]
    assert all("financial year" not in r["m"] and "MARK" not in r["m"] for r in logged)

    # A cap per scope.
    monkeypatch.setattr(tasks_router, "NOTES_PER_SCOPE", 2)
    assert (await add(employee, "Second note", "personal")).status_code == 201
    assert (await add(employee, "Third note", "personal")).status_code == 201
    full = await add(employee, "Fourth note", "personal")
    assert full.status_code == 409 and "Remove one first" in full.text


def test_memory_policy_limits_and_targets() -> None:
    notes = [orchestrator.Note(None, False, f"Company fact number {i}") for i in range(30)]
    block = orchestrator.notes_for("finance", notes)
    assert block.count("\n- ") == orchestrator.NOTES_MAX
    long = [orchestrator.Note(None, True, "x" * 490) for _ in range(10)]
    block = orchestrator.notes_for("finance", long)
    assert len(block) < orchestrator.NOTES_CHARS + 400 and block.count("(from the person asking)") == 5
    targeted = [orchestrator.Note("marketing", False, "Only marketing"), orchestrator.Note("finance", False, "Mine")]
    assert "Only marketing" not in orchestrator.notes_for("finance", targeted)
    assert "Mine" in orchestrator.notes_for("finance", targeted)
    assert orchestrator.notes_for("finance", []) == ""
