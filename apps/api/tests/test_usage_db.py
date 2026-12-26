"""AI usage records (E4-6) against a real PostgreSQL: one record per model call, including failed
calls and rejected answers; the company's billing people see totals and the latest calls, other
members do not; records cannot be written for someone else's request or changed afterwards; staff
see per-company totals only. Synthetic data."""

import uuid
from collections.abc import Sequence
from typing import Any

import asyncpg
import pytest

from c2c_api import cli
from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Gateway, MemoryUsageCounter
from c2c_api.ai.providers import FakeProvider, Message, ProviderUnavailable
from tests.conftest import TestUser
from tests.test_business_db import _join, _org
from tests.test_credits_db import _as
from tests.test_support_db import _staff
from tests.test_tasks_db import _act, _phase, _plan

pytestmark = pytest.mark.db

UNITS = 50.0  # per simulated answer: 0.5 credits at the default 100 units per credit


def _fake(monkeypatch, failing: list[bool]) -> None:  # type: ignore[no-untyped-def]
    plans = {"n": 0}

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            plans["n"] += 1
            return "not the JSON that was asked for" if plans["n"] == 1 else _plan("finance")
        if phase == "act":
            last = messages[-1].content
            return (
                _act("final", answer="## Summary\nIt is 4.")
                if last.startswith("Result of")
                else _act("tool", "calc.evaluate", "2 + 2")
            )
        if failing[0]:
            raise ProviderUnavailable("busy")
        return "The answer is 4.\n\nPrepared by Finance AI"

    gw = Gateway(
        provider=FakeProvider(responder=responder, units_per_call=UNITS),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])


async def test_every_call_is_recorded_and_shown_to_billing_people_only(  # type: ignore[no-untyped-def]
    client, monkeypatch, database, app_conn, admin_conn
) -> None:
    failing = [True]
    _fake(monkeypatch, failing)
    owner, employee = TestUser("us-owner"), TestUser("us-emp")
    org = await _org(client, owner, "Usage Co")
    await _join(client, owner, org, employee, "standard_employee")

    r = await client.post(f"/v1/orgs/{org}/tasks", json={"request": "What is 2 + 2?"}, headers=owner.headers)
    await orchestrator.drain()
    task_id = r.json()["id"]
    failing[0] = False
    assert (await client.post(f"/v1/orgs/{org}/tasks/{task_id}/retry", headers=owner.headers)).status_code == 202
    await orchestrator.drain()
    task = (await client.get(f"/v1/orgs/{org}/tasks/{task_id}", headers=owner.headers)).json()
    assert task["status"] == "completed"

    usage = await client.get(f"/v1/orgs/{org}/usage", headers=owner.headers)
    assert usage.status_code == 200, usage.text
    u = usage.json()
    # Plan: a wrong-form answer, then a good one. Work: tool, then final. Summary: three provider
    # errors (first try and two retries), then, after Retry, a good answer.
    assert u["totals"] == {
        "calls": 8,
        "failed_calls": 4,
        "input_tokens": u["totals"]["input_tokens"],
        "output_tokens": u["totals"]["output_tokens"],
        "units": 250.0,
        "credits": 2.5,
    }
    # What the page calls charged is the balance change in the ledger, not the size of the
    # measured work above: here it also has the 0.1 for using a tool.
    ledger = (await client.get(f"/v1/orgs/{org}/credits?changes_only=true", headers=owner.headers)).json()
    taken = sum(x["amount"] for x in ledger["transactions"] if x["kind"] == "commit")
    assert u["charged"] == pytest.approx(taken) == pytest.approx(2.6)
    assert sum(d["credits"] for d in u["charged_by_day"]) == pytest.approx(taken)
    assert u["totals"]["input_tokens"] > 0 and u["totals"]["output_tokens"] > 0
    assert {g["key"]: g["calls"] for g in u["by_agent"]} == {"executive": 6, "finance": 2}
    assert sum(g["calls"] for g in u["by_model"]) == 8 and len(u["by_day"]) == 1
    outcomes = [(c["purpose"], c["outcome"]) for c in reversed(u["recent"])]
    assert outcomes == [
        ("executive.plan", "invalid_answer"),
        ("executive.plan", "ok"),
        ("finance.work", "ok"),
        ("finance.work", "ok"),
        *[("executive.consolidate", "provider_error")] * 3,
        ("executive.consolidate", "ok"),
    ]
    errors = [c for c in u["recent"] if c["outcome"] == "provider_error"]
    assert all(c["units"] == 0 and c["input_tokens"] == 0 and c["simulated"] is False for c in errors)
    assert all(c["simulated"] for c in u["recent"] if c["outcome"] != "provider_error")
    # No prompt or answer text in a usage record.
    assert set(u["recent"][0]) == {
        "id", "at", "task_id", "agent", "purpose", "model", "outcome", "input_tokens",
        "output_tokens", "units", "credits", "latency_ms", "simulated",
    }  # fmt: skip

    # An employee without billing.read cannot open the company's usage, nor read its records.
    denied = await client.get(f"/v1/orgs/{org}/usage", headers=employee.headers)
    assert denied.status_code == 403
    async with app_conn.transaction():
        await _as(app_conn, employee, org)
        assert await app_conn.fetchval("SELECT count(*) FROM c2c.usage_records") == 0
    async with app_conn.transaction():
        await _as(app_conn, owner, org)
        assert await app_conn.fetchval("SELECT count(*) FROM c2c.usage_records") == 8

    # Nobody can record usage against someone else's request ...
    step_id = await admin_conn.fetchval(
        "SELECT id FROM c2c.task_steps WHERE task_id = $1 AND position = 0", uuid.UUID(task_id)
    )
    async with app_conn.transaction():
        await _as(app_conn, employee, org)
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app_conn.execute(
                "INSERT INTO c2c.usage_records (org_id, task_id, step_id, agent_key, purpose, provider, model,"
                " outcome) VALUES ($1, $2, $3, 'executive', 'x', 'fake', 'big', 'ok')",
                uuid.UUID(org),
                uuid.UUID(task_id),
                step_id,
            )
    # ... nor change a record, not even its own (no UPDATE right) ...
    async with app_conn.transaction():
        await _as(app_conn, owner, org)
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app_conn.execute("UPDATE c2c.usage_records SET units = 0")
    # ... and the owner role cannot change or delete them either.
    with pytest.raises(asyncpg.InsufficientPrivilegeError, match="append_only"):
        await admin_conn.execute("UPDATE c2c.usage_records SET units = 0 WHERE org_id = $1", uuid.UUID(org))
    with pytest.raises(asyncpg.InsufficientPrivilegeError, match="append_only"):
        await admin_conn.execute("DELETE FROM c2c.usage_records WHERE org_id = $1", uuid.UUID(org))

    # C2C staff see the company's 30-day totals in the client list (numbers only); clients cannot
    # call the staff function.
    admin = await _staff(client, monkeypatch, database, "us-admin", "platform_admin")
    try:
        listed = (await client.get("/v1/platform/orgs", headers=admin.mfa_headers)).json()
        mine = next(o for o in listed if o["id"] == org)
        assert (mine["ai_calls_30d"], mine["ai_units_30d"]) == (8, 250.0)
    finally:
        await cli.revoke(admin.email)
    async with app_conn.transaction():
        await _as(app_conn, owner, org)
        with pytest.raises(asyncpg.InsufficientPrivilegeError, match="platform_permission_denied"):
            await app_conn.fetch("SELECT * FROM c2c.platform_ai_usage(30)")
