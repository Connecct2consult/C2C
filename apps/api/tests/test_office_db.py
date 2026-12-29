"""The live office (GET /office) and requests to one named AI employee, against a real PostgreSQL:
who did what is recorded, nothing private is in it, a message to a busy employee waits and then
starts by itself, answered questions go away, and a colleague's request shows nothing but that it is
there. Synthetic data."""

import json
import uuid
from collections.abc import Sequence
from typing import Any

import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.providers import Message
from tests.conftest import TestUser
from tests.test_business_db import _join, _org
from tests.test_tasks_db import _act, _create, _get, _phase, _use

pytestmark = pytest.mark.db

SECRET = "SECRET-INSTRUCTION-7"


def _responder(seen: list[list[str]] | None = None, *, question: str = "", tool: bool = False):  # type: ignore[no-untyped-def]
    used = {"tool": not tool}

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            keys = schema["properties"]["assignments"]["items"]["properties"]["agent"]["enum"]  # type: ignore[index]
            if seen is not None:
                seen.append(keys)
            first = "finance" if tool else "marketing" if "marketing" in keys else keys[0]
            return json.dumps(
                {
                    "needs_input": bool(question),
                    "question": question,
                    "assignments": [{"agent": first, "instruction": SECRET, "after": []}],
                }
            )
        if phase == "act":
            if not used["tool"]:
                used["tool"] = True
                return _act("tool", "calc.evaluate", "1+1")
            return _act("final", answer="## Summary\nWORK-OUTPUT-9 done")
        return "The answer.\n\nPrepared by Marketing AI"

    return responder


async def _office(client, user: TestUser, org: str) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    r = await client.get(f"/v1/orgs/{org}/office", headers=user.headers)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


async def _ask(client, user: TestUser, org: str, status: int = 202, **body: Any) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    body = {"request": "Write about our sourdough", **body}
    r = await client.post(f"/v1/orgs/{org}/tasks", json=body, headers=user.headers)
    assert r.status_code == status, r.text
    return r.json()  # type: ignore[no-any-return]


async def test_the_office_tells_who_did_what_and_nothing_private(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _use(monkeypatch, _responder(tool=True))
    owner = TestUser("office-steps")
    org = await _org(client, owner, "Office Co")
    await _create(client, owner, org, "Write about our sourdough")
    office = await _office(client, owner, org)
    (task,) = office["tasks"]
    events = [(e["type"], e["agent"]) for e in task["events"]]
    work = [t for t, a in events if a == "finance"]
    assert work == ["step.started", "work.reading", "tool.started", "tool.used", "work.using", "step.completed"], events
    assert next(e["tool"] for e in task["events"] if e["type"] == "tool.used") == "calc.evaluate"
    assert events[-1][0] == "task.completed"
    # Neither the instruction the Executive AI wrote nor the specialist's raw work leaves the server.
    raw = json.dumps(office)
    assert SECRET not in raw and "WORK-OUTPUT-9" not in raw
    assert {m["key"] for m in office["team"]} >= {"executive", "marketing", "sales"}


async def test_a_request_to_one_employee_goes_to_that_employee(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    seen: list[list[str]] = []
    _use(monkeypatch, _responder(seen))
    owner = TestUser("office-named")
    org = await _org(client, owner, "Named Co")
    task = await _ask(client, owner, org, agent_key="fpa")
    await orchestrator.drain()
    assert seen == [["fpa"]]  # code decides, not the AI
    done = await _get(client, owner, org, task["id"])
    assert [s["agent_key"] for s in done["steps"]] == ["executive", "fpa", "executive"]
    assert (await _office(client, owner, org))["tasks"][0]["agent"] == "fpa"
    # Not in the team, not ready yet, or the lead (who simply gets the request).
    await _ask(client, owner, org, 409, agent_key="nobody")
    await _ask(client, owner, org, 409, agent_key="sales")
    await _ask(client, owner, org, agent_key="executive")
    await orchestrator.drain()
    assert len(seen[-1]) > 1


async def test_a_message_to_a_busy_employee_waits_and_starts_next(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    _use(monkeypatch, _responder())
    owner = TestUser("office-queue")
    org = await _org(client, owner, "Queue Co")
    await _ask(client, owner, org, request="Say hello")  # opens the wallet
    await orchestrator.drain()
    await admin_conn.execute("UPDATE c2c.credit_wallets SET balance = 100 WHERE org_id = $1", uuid.UUID(org))
    real, held = orchestrator.schedule, []
    monkeypatch.setattr(orchestrator, "schedule", lambda *a: held.append(a))
    first = await _ask(client, owner, org, agent_key="marketing")
    second = await _ask(client, owner, org, agent_key="marketing", request="Also add a picture idea")
    third = await _ask(client, owner, org, agent_key="marketing", request="And a shorter title")
    other = await _ask(client, owner, org, agent_key="finance", request="What is 2 plus 2?")
    assert [str(a[0]) for a in held] == [first["id"], other["id"]]  # someone free starts at once
    waiting = {t["id"]: t["waits_for"] for t in (await _office(client, owner, org))["tasks"]}
    assert waiting[second["id"]] == first["id"] and waiting[third["id"]] == second["id"]
    assert waiting[first["id"]] is None

    monkeypatch.setattr(orchestrator, "schedule", real)
    orchestrator.schedule(*held[0])
    await orchestrator.drain()
    done = {t["id"]: t for t in (await _office(client, owner, org))["tasks"]}
    assert [done[t["id"]]["status"] for t in (first, second, third)] == ["completed"] * 3
    assert done[first["id"]]["finished_at"] <= done[second["id"]]["started_at"]
    assert done[second["id"]]["waits_for"] is None


async def test_a_waiting_message_sets_credits_aside_only_when_it_starts(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    _use(monkeypatch, _responder())
    owner = TestUser("office-credits")
    org = await _org(client, owner, "Credit Co")
    real, held = orchestrator.schedule, []
    monkeypatch.setattr(orchestrator, "schedule", lambda *a: held.append(a))
    await _ask(client, owner, org, agent_key="marketing")
    before = (await client.get(f"/v1/orgs/{org}/credits", headers=owner.headers)).json()["reserved"]
    second = await _ask(client, owner, org, agent_key="marketing", request="Also add a picture idea")
    assert (await client.get(f"/v1/orgs/{org}/credits", headers=owner.headers)).json()["reserved"] == before
    # The credits ran out meanwhile: it says so, and can be tried again once there are more.
    await orchestrator.run_task(*held[0])
    await admin_conn.execute("UPDATE c2c.credit_wallets SET balance = 0 WHERE org_id = $1", uuid.UUID(org))
    monkeypatch.setattr(orchestrator, "schedule", real)
    await _office(client, owner, org)
    await orchestrator.drain()
    out = await _get(client, owner, org, second["id"])
    assert (out["status"], out["can_retry"]) == ("failed", True) and "credits" in out["error"]


async def test_a_waiting_message_starts_even_after_a_restart(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _use(monkeypatch, _responder())
    owner = TestUser("office-restart")
    org = await _org(client, owner, "Restart Co")
    real, held = orchestrator.schedule, []
    monkeypatch.setattr(orchestrator, "schedule", lambda *a: held.append(a))
    await _ask(client, owner, org, agent_key="marketing")
    second = await _ask(client, owner, org, agent_key="marketing", request="Also add a picture idea")
    await orchestrator.run_task(*held[0])  # it ends, but the server stops before the next one starts
    assert (await _get(client, owner, org, second["id"]))["status"] == "queued"
    monkeypatch.setattr(orchestrator, "schedule", real)
    await _office(client, owner, org)
    await orchestrator.drain()
    assert (await _get(client, owner, org, second["id"]))["status"] == "completed"


async def test_a_question_goes_away_once_it_is_answered(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _use(monkeypatch, _responder(question="Which bakery?"))
    owner = TestUser("office-ask")
    org = await _org(client, owner, "Ask Co")
    asked = await _ask(client, owner, org, agent_key="marketing")
    await orchestrator.drain()
    (task,) = (await _office(client, owner, org))["tasks"]
    assert (task["status"], task["question"]) == ("needs_input", "Which bakery?")
    seen: list[list[str]] = []
    _use(monkeypatch, _responder(seen))
    await _ask(client, owner, org, answers_task_id=asked["id"], request="Write about sourdough. The one in town")
    await orchestrator.drain()
    assert seen == [["marketing"]]  # the same employee goes on with it
    tasks = (await _office(client, owner, org))["tasks"]
    assert asked["id"] not in [t["id"] for t in tasks]
    await _ask(client, owner, org, 409, answers_task_id=tasks[0]["id"])  # nothing was asked there


async def test_colleagues_see_no_steps_and_other_companies_see_nothing(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    _use(monkeypatch, _responder(question="Which bakery?"))
    owner, emp, other = TestUser("office-own"), TestUser("office-emp"), TestUser("office-other")
    org = await _org(client, owner, "Private Co")
    await _join(client, owner, org, emp, "standard_employee")
    task = await _ask(client, owner, org, request="Write about the PRIVATE merger")
    await orchestrator.drain()
    office = await _office(client, emp, org)
    assert office["tasks"] == [] and "PRIVATE" not in json.dumps(office)
    await _ask(client, emp, org, 404, answers_task_id=task["id"])
    await _org(client, other, "Elsewhere Co")
    r = await client.get(f"/v1/orgs/{org}/office", headers=other.headers)
    assert r.status_code in (403, 404)
    assert uuid.UUID(task["id"])


async def test_older_finished_work_is_left_out(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    _use(monkeypatch, _responder())
    owner = TestUser("office-old")
    org = await _org(client, owner, "Old Co")
    task = await _create(client, owner, org, "Write about our sourdough")
    assert len((await _office(client, owner, org))["tasks"]) == 1
    await admin_conn.execute(
        "UPDATE c2c.tasks SET finished_at = now() - interval '3 days' WHERE id = $1", uuid.UUID(task["id"])
    )
    assert (await _office(client, owner, org))["tasks"] == []
