"""Work shared between several specialists (E4-1) against a real PostgreSQL: the Executive gives
one request to up to three specialists; those with nothing to wait for run at the same time, one
that waits gets the earlier work; the summary brings it together; which step waits for which is
saved; plans that wait for a later step or repeat a specialist are sent back; when one branch
fails, finished work is kept and only the rest runs again. Synthetic data."""

import json
from collections.abc import Sequence
from typing import Any

import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Gateway, MemoryUsageCounter
from c2c_api.ai.providers import FakeProvider, Message, ProviderUnavailable
from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_credits_db import _as
from tests.test_tasks_db import _act, _create, _get, _phase

pytestmark = pytest.mark.db


def _plan(*assignments: tuple[str, str, list[int]]) -> str:
    return json.dumps(
        {
            "needs_input": False,
            "question": "",
            "assignments": [{"agent": a, "instruction": i, "after": after} for a, i, after in assignments],
        }
    )


TEAM = _plan(
    ("finance", "Build the budget", []),
    ("marketing", "Plan the campaign", []),
    ("business_analyst", "Combine budget and campaign", [1, 2]),
)


def _use(monkeypatch, responder) -> None:  # type: ignore[no-untyped-def]
    gw = Gateway(
        provider=FakeProvider(responder=responder, units_per_call=10.0),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])


def _instruction(messages: Sequence[Message]) -> str:
    text = messages[1].content
    for name in ("Build the budget", "Plan the campaign", "Combine budget and campaign"):
        if name in text:
            return name
    return "?"


async def test_three_specialists_two_at_once_then_one_that_waits(client, monkeypatch, app_conn) -> None:  # type: ignore[no-untyped-def]
    seen: dict[str, str] = {}

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return TEAM
        if phase == "act":
            which = _instruction(messages)
            seen[which] = messages[1].content
            work = {"Build the budget": "Budget 100", "Plan the campaign": "Campaign 3 posts"}.get(which, "Both fit")
            return _act("final", answer=f"## Summary\n{work}")
        seen["summary"] = messages[1].content
        return "Budget 100 covers 3 posts.\n\nPrepared by Finance AI, Marketing AI and Business Analyst AI"

    _use(monkeypatch, responder)
    owner = TestUser("team-owner")
    org = await _org(client, owner, "Team Co")
    task = await _get(client, owner, org, (await _create(client, owner, org, "Plan a budget and a campaign"))["id"])
    assert task["status"] == "completed", task["error"]

    steps = task["steps"]
    assert [(s["position"], s["kind"], s["agent_key"]) for s in steps] == [
        (0, "plan", "executive"),
        (1, "specialist", "finance"),
        (2, "specialist", "marketing"),
        (3, "specialist", "business_analyst"),
        (4, "consolidate", "executive"),
    ]
    assert all(s["status"] == "completed" for s in steps)
    # Only the combining step was given the earlier work; the first two saw none.
    assert "Work already done" not in seen["Build the budget"]
    assert "Work already done" not in seen["Plan the campaign"]
    combine = seen["Combine budget and campaign"]
    assert "Work already done by Finance AI" in combine and "Budget 100" in combine
    assert "Work already done by Marketing AI" in combine and "Campaign 3 posts" in combine
    # The summary had all three pieces of work.
    assert all(f"Work from {n}" in seen["summary"] for n in ("Finance AI", "Marketing AI", "Business Analyst AI"))
    assert "Prepared by Finance AI, Marketing AI and Business Analyst AI" in seen["summary"]
    shared = [e["message"] for e in task["events"] if e["type"] == "plan.shared"]
    assert shared == [
        "Adam (Executive AI) shared the work between David (Finance AI), Sarah (Marketing AI)"
        " and Maya (Business Analyst AI)."
    ]

    # The waits are saved, for the request's creator only.
    async with app_conn.transaction():
        await _as(app_conn, owner, org)
        rows = await app_conn.fetch(
            "SELECT step_position, depends_on FROM c2c.task_dependencies WHERE task_id = $1 ORDER BY 1, 2",
            task["id"],
        )
    assert [tuple(r) for r in rows] == [(3, 1), (3, 2)]
    # All five steps' work is charged: 5 model calls x 10 units = 0.5 credits.
    assert task["credits"] == 0.5


async def test_independent_specialists_run_at_the_same_time(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    order: list[str] = []

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return _plan(("finance", "Build the budget", []), ("marketing", "Plan the campaign", []))
        if phase == "act":
            order.append(_instruction(messages))
            return _act("final", answer="## Summary\nDone")
        return "Done.\n\nPrepared by Finance AI and Marketing AI"

    _use(monkeypatch, responder)
    owner = TestUser("team-par")
    org = await _org(client, owner, "Parallel Co")
    task = await _get(client, owner, org, (await _create(client, owner, org, "Budget and campaign"))["id"])
    assert task["status"] == "completed"
    kinds = [e["type"] for e in task["events"] if e["type"] in ("step.started", "step.completed")]
    # Plan started and completed, then both specialists started before either completed.
    assert kinds[:4] == ["step.started", "step.completed", "step.started", "step.started"], kinds
    assert sorted(order) == ["Build the budget", "Plan the campaign"]


async def test_bad_plans_are_sent_back(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    plans = iter(
        [
            _plan(
                ("finance", "Build the budget", [2]), ("marketing", "Plan the campaign", [])
            ),  # waits for a later one
            _plan(("finance", "Build the budget", []), ("finance", "Again", [])),  # same specialist twice
            _plan(("finance", "Build the budget", [])),
        ]
    )
    calls = {"plan": 0}

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            calls["plan"] += 1
            return next(plans)
        if phase == "act":
            return _act("final", answer="## Summary\nBudget 100")
        return "Budget 100.\n\nPrepared by Finance AI"

    _use(monkeypatch, responder)
    owner = TestUser("team-bad")
    org = await _org(client, owner, "Bad Plan Co")
    task = await _get(client, owner, org, (await _create(client, owner, org, "Build a budget"))["id"])
    assert task["status"] == "completed"
    assert calls["plan"] == 3
    assert [s["kind"] for s in task["steps"]] == ["plan", "specialist", "consolidate"]
    assert task["steps"][0]["attempts"] == 3


async def test_one_branch_fails_finished_work_is_kept(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    broken = [True]
    calls: list[str] = []

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return _plan(("finance", "Build the budget", []), ("marketing", "Plan the campaign", []))
        if phase == "act":
            which = _instruction(messages)
            calls.append(which)
            if which == "Plan the campaign" and broken[0]:
                raise ProviderUnavailable("busy")
            return _act("final", answer=f"## Summary\n{which} done")
        calls.append("summary")
        return "All done.\n\nPrepared by Finance AI and Marketing AI"

    _use(monkeypatch, responder)
    owner = TestUser("team-fail")
    org = await _org(client, owner, "Branch Co")
    task_id = (await _create(client, owner, org, "Budget and campaign"))["id"]
    task = await _get(client, owner, org, task_id)
    assert (task["status"], task["failure_kind"]) == ("failed", "provider")
    assert [s["status"] for s in task["steps"]] == ["completed", "completed", "failed"]
    assert calls.count("Build the budget") == 1 and calls.count("Plan the campaign") == 3

    broken[0] = False
    assert (await client.post(f"/v1/orgs/{org}/tasks/{task_id}/retry", headers=owner.headers)).status_code == 202
    await orchestrator.drain()
    again = await _get(client, owner, org, task_id)
    assert again["status"] == "completed"
    # The finished budget was kept, not done again.
    assert calls.count("Build the budget") == 1 and calls.count("Plan the campaign") == 4
    assert calls[-1] == "summary"


def test_plan_checks_and_plans_saved_before_sharing() -> None:
    old = json.dumps({"needs_input": False, "question": "", "agent": "finance", "instruction": "Do it"})
    plan = orchestrator.Plan.parse(old)
    assert [(a.agent, a.instruction, a.after) for a in plan.assignments] == [("finance", "Do it", [])]
    with pytest.raises(ValueError, match="unknown specialist"):
        orchestrator.Plan.parse(_plan(("legal", "Check", [])), ["finance"])
    with pytest.raises(ValueError, match="1 to 3"):
        orchestrator.Plan.parse(_plan())
    four = [("finance", "a", []), ("fpa", "b", []), ("marketing", "c", []), ("business_analyst", "d", [])]
    with pytest.raises(ValueError, match="1 to 3"):
        orchestrator.Plan.parse(_plan(*four))
    asking = json.dumps({"needs_input": True, "question": "Which year?", "assignments": []})
    assert orchestrator.Plan.parse(asking).asks
