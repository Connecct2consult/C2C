"""Limits per request (E4-2) against a real PostgreSQL: a request stops before the model call that
would go past its limit of model calls, credits or time; the stop is saved and shown, no further
model call is made, and only finished steps are charged. Synthetic data."""

from collections.abc import Sequence
from typing import Any

import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Gateway, MemoryUsageCounter
from c2c_api.ai.providers import FakeProvider, Message
from c2c_api.core.config import get_settings
from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_tasks_db import _act, _create, _get, _phase, _plan

pytestmark = pytest.mark.db

UNITS = 50.0  # per simulated answer: 0.5 credits at the default 100 units per credit


def _fake(monkeypatch) -> list[str]:  # type: ignore[no-untyped-def]
    """The specialist keeps asking for a tool; every model call is logged by phase."""
    calls: list[str] = []

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        calls.append(phase)
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            return _act("tool", "calc.evaluate", "2 + 2")
        return "It is 4.\n\nPrepared by Finance AI"

    gw = Gateway(
        provider=FakeProvider(responder=responder, units_per_call=UNITS),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])
    return calls


def _limit_events(task: dict) -> list[str]:  # type: ignore[type-arg]
    return [e["message"] for e in task["events"] if e["type"] == "task.limit"]


async def test_model_call_limit_stops_the_request(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls = _fake(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_task_max_model_calls", 3)
    owner = TestUser("lim-calls")
    org = await _org(client, owner, "Limit Calls Co")

    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "failed"
    assert "more steps than the AI team may take" in task["error"]
    assert calls == ["plan", "act", "act"]  # the fourth call was never made
    assert _limit_events(task) == ["The request reached its model calls limit."]
    assert (task["failure_kind"], task["can_retry"]) == ("limit", True)
    # Only the finished plan step is charged; the stopped work step is not.
    assert task["credits"] == 0.5


async def test_credit_cap_stops_the_request(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls = _fake(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_task_max_credits", 1.5)
    owner = TestUser("lim-credits")
    org = await _org(client, owner, "Limit Credits Co")

    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "failed"
    assert "reached its limit of 1.5 AI credits" in task["error"]
    # Plan 0.5, then work 0.5 + tool 0.1 and work 0.5 + tool 0.1 = 1.7 >= 1.5: stopped there.
    assert calls == ["plan", "act", "act"]
    assert _limit_events(task) == ["The request reached its credits limit."]
    assert task["credits"] == 0.5

    # Trying again cannot get past the cap, so it is not offered and is refused (E4-3).
    assert (task["failure_kind"], task["can_retry"]) == ("credit_cap", False)
    r = await client.post(f"/v1/orgs/{org}/tasks/{task['id']}/retry", headers=owner.headers)
    assert r.status_code == 409 and "cannot help" in r.text
    assert calls == ["plan", "act", "act"]


async def test_time_limit_stops_the_request(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls = _fake(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_task_max_seconds", 0)
    owner = TestUser("lim-time")
    org = await _org(client, owner, "Limit Time Co")

    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "failed"
    assert "took longer than the AI team may spend on one request (1 minute)" in task["error"]
    assert calls == []
    assert _limit_events(task) == ["The request reached its time limit."]
    assert (task["failure_kind"], task["can_retry"]) == ("limit", True)
    assert task["credits"] == 0


async def test_default_limits_leave_room_for_a_normal_request(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls = _fake(monkeypatch)
    owner = TestUser("lim-normal")
    org = await _org(client, owner, "Limit Normal Co")
    settings = get_settings()
    assert (settings.ai_task_max_seconds, settings.ai_task_max_model_calls, settings.ai_task_max_credits) == (
        300,
        20,
        10,
    )

    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    # This fake specialist never finishes, so it stops on the AI employee's own tool limit,
    # well inside the request's limits.
    assert task["status"] == "failed" and "did not finish within its limits" in task["error"]
    assert _limit_events(task) == []
    assert (task["failure_kind"], task["can_retry"]) == ("step", True)
    assert calls[0] == "plan" and len(calls) <= settings.ai_task_max_model_calls


async def _low_balance(client, admin_conn, name: str, balance: float) -> tuple[TestUser, str]:  # type: ignore[no-untyped-def]
    owner = TestUser(name)
    org = await _org(client, owner, f"{name} Co")
    await admin_conn.execute("UPDATE c2c.credit_wallets SET balance = $2 WHERE org_id = $1::uuid", org, balance)
    return owner, org


async def _wallet(admin_conn, org: str) -> tuple[float, float]:  # type: ignore[no-untyped-def]
    row = await admin_conn.fetchrow("SELECT balance, reserved FROM c2c.credit_wallets WHERE org_id = $1::uuid", org)
    return float(row["balance"]), float(row["reserved"])


async def test_a_request_stops_at_the_credits_it_set_aside(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    calls = _fake(monkeypatch)
    owner, org = await _low_balance(client, admin_conn, "lim-budget", 0.8)

    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "failed"
    assert "used all the AI credits your company had available" in task["error"]
    # Plan 0.5, then work 0.5 + tool 0.1 = 1.1 >= 0.8 set aside: stopped before the next call.
    assert calls == ["plan", "act"]
    assert _limit_events(task) == ["The request reached its budget limit."]
    assert (task["failure_kind"], task["can_retry"]) == ("limit", True)
    assert task["credits"] == 0.5
    assert await _wallet(admin_conn, org) == (0.3, 0.0)  # never below zero


async def test_the_balance_never_goes_below_zero(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    calls: list[str] = []

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        calls.append(phase)
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            return _act("final", answer="## Summary\nIt is 4.")
        return "It is 4.\n\nPrepared by Finance AI"

    gw = Gateway(
        provider=FakeProvider(responder=responder, units_per_call=UNITS),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])
    owner, org = await _low_balance(client, admin_conn, "lim-floor", 0.6)

    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    # Plan 0.5 (< 0.6, so the work step runs) and work 0.5 finished: 1.0 of work, 0.6 available.
    assert calls == ["plan", "act"]
    assert task["status"] == "failed" and _limit_events(task) == ["The request reached its budget limit."]
    assert task["credits"] == 0.6
    assert await _wallet(admin_conn, org) == (0.0, 0.0)
    waived = await admin_conn.fetchval(
        "SELECT details->>'waived' FROM c2c.credit_transactions WHERE task_id = $1::uuid AND kind = 'commit'",
        task["id"],
    )
    assert float(waived) == 0.4
