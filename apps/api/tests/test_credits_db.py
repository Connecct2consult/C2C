"""AI credits (E2-7) against a real PostgreSQL: introductory credits, reserve and settle around a
task, no double charge on retry or a repeated settle, refusal when too few are left, the ledger
cannot be changed, and only staff with platform.config.manage can add credits. Synthetic data."""

import json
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
from tests.test_support_db import _staff
from tests.test_tasks_db import _act, _phase, _plan

pytestmark = pytest.mark.db

UNITS = 50.0  # per simulated answer: 0.5 credits at the default 100 units per credit


def _fake(monkeypatch, *, fail_consolidate: list[bool] | None = None) -> FakeProvider:  # type: ignore[no-untyped-def]
    actions = {"n": 0}

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            actions["n"] += 1
            return (
                _act("tool", "calc.evaluate", "2 + 2")
                if actions["n"] % 2
                else _act("final", answer="## Summary\nIt is 4.")
            )
        if fail_consolidate and fail_consolidate[0]:
            raise ProviderUnavailable("busy")
        return "The answer is 4.\n\nPrepared by Finance AI."

    fake = FakeProvider(responder=responder, units_per_call=UNITS)
    gw = Gateway(
        provider=fake, model_large="big", model_small="small", daily_unit_limit=0, counter=MemoryUsageCounter()
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])
    return fake


async def _credits(client, user: TestUser, org: str) -> dict:  # type: ignore[no-untyped-def, type-arg]
    r = await client.get(f"/v1/orgs/{org}/credits", headers=user.headers)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


async def _ask(client, user: TestUser, org: str):  # type: ignore[no-untyped-def]
    r = await client.post(f"/v1/orgs/{org}/tasks", json={"request": "What is 2 + 2?"}, headers=user.headers)
    await orchestrator.drain()
    return r


async def _as(conn: asyncpg.Connection, user: TestUser, org: str) -> None:
    await conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(user.id))
    await conn.execute("SELECT set_config('app.current_org_id', $1, true)", org)


async def test_intro_credits_reserve_and_charge_once(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _fake(monkeypatch)
    owner, employee = TestUser("cr-owner"), TestUser("cr-emp")
    org = await _org(client, owner, "Credit Co")
    await _join(client, owner, org, employee, "standard_employee")

    start = await _credits(client, owner, org)
    assert (start["balance"], start["reserved"], start["available"]) == (5, 0, 5)
    assert [(t["kind"], t["amount"], t["reason"]) for t in start["transactions"]] == [
        ("grant", 5, "Introductory credits")
    ]

    r = await _ask(client, owner, org)
    assert r.status_code == 202, r.text
    task = (await client.get(f"/v1/orgs/{org}/tasks/{r.json()['id']}", headers=owner.headers)).json()
    assert task["status"] == "completed", task
    # 4 answers x 50 units = 200 units = 2 credits, plus 0.1 for the one tool used.
    assert task["credits"] == 2.1
    after = await _credits(client, owner, org)
    assert (after["balance"], after["reserved"], after["available"]) == (2.9, 0, 2.9)
    kinds = [(t["kind"], t["amount"]) for t in reversed(after["transactions"])]
    assert kinds == [("grant", 5), ("reserve", 5), ("commit", 2.1), ("release", 5)]  # sets aside up to 10
    # The customer's history page asks for balance changes only.
    r = await client.get(f"/v1/orgs/{org}/credits?changes_only=true", headers=owner.headers)
    assert [(t["kind"], t["amount"], t["balance_after"]) for t in r.json()["transactions"]] == [
        ("commit", 2.1, 2.9),
        ("grant", 5, 5),
    ]

    # An employee sees the balance (to know if they can ask) but not the billing history.
    seen = await _credits(client, employee, org)
    assert seen["available"] == 2.9 and seen["transactions"] == []


async def test_refused_when_too_few_credits_and_staff_can_add(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    _fake(monkeypatch)
    owner = TestUser("cr-low")
    org = await _org(client, owner, "Low Credit Co")
    emp = await _staff(client, monkeypatch, database, "cr-emp-staff", "internal_employee")
    admin = await _staff(client, monkeypatch, database, "cr-admin", "platform_admin")
    try:
        path = f"/v1/platform/orgs/{org}/credits"
        body = {"amount": -4.8, "reason": "Test: use up the credits"}
        # A client, an employee without platform.config.manage, and a session without two-factor: refused.
        assert (await client.post(path, json=body, headers=owner.mfa_headers)).status_code == 403
        assert (await client.post(path, json=body, headers=emp.mfa_headers)).status_code == 403
        assert (await client.post(path, json=body, headers=admin.headers)).json()["error"]["code"] == "mfa_required"

        key = {"Idempotency-Key": f"test-{uuid.uuid4()}"}
        first = await client.post(path, json=body, headers={**admin.mfa_headers, **key})
        assert first.status_code == 200, first.text
        assert first.json() == {"applied": True, "balance": 0.2, "reserved": 0}
        again = await client.post(path, json=body, headers={**admin.mfa_headers, **key})
        assert again.json() == {"applied": False, "balance": 0.2, "reserved": 0}  # not taken twice

        r = await _ask(client, owner, org)
        assert r.status_code == 402 and r.json()["error"]["code"] == "credits_insufficient"
        assert (await client.get(f"/v1/orgs/{org}/tasks", headers=owner.headers)).json() == []  # nothing was created

        added = await client.post(
            path,
            json={"amount": 10, "reason": "Test top-up"},
            headers={**admin.mfa_headers, "Idempotency-Key": f"top-{uuid.uuid4()}"},
        )
        assert added.json()["balance"] == 10.2
        assert (await _ask(client, owner, org)).status_code == 202

        listed = (await client.get("/v1/platform/orgs", headers=admin.mfa_headers)).json()
        mine = next(o for o in listed if o["id"] == org)
        assert mine["credits_balance"] == 8.1 and mine["credits_reserved"] == 0
        history = (await _credits(client, owner, org))["transactions"]
        assert [t["reason"] for t in history if t["kind"] == "adjust"] == ["Test top-up", "Test: use up the credits"]
        audit = (await client.get("/v1/platform/audit", headers=admin.mfa_headers)).json()
        assert sum(a["action"] == "platform.credits.adjusted" for a in audit) >= 2
    finally:
        await cli.revoke(emp.email)
        await cli.revoke(admin.email)


async def test_retry_after_failure_never_charges_twice(client, monkeypatch, app_conn, admin_conn) -> None:  # type: ignore[no-untyped-def]
    failing = [True]
    _fake(monkeypatch, fail_consolidate=failing)
    owner = TestUser("cr-retry")
    org = await _org(client, owner, "Retry Credit Co")

    task_id = (await _ask(client, owner, org)).json()["id"]
    task = (await client.get(f"/v1/orgs/{org}/tasks/{task_id}", headers=owner.headers)).json()
    assert task["status"] == "failed"
    # Plan (1 answer) and specialist (2 answers, 1 tool) finished: 1.5 + 0.1. The failed step is free.
    assert task["credits"] == 1.6
    assert (await _credits(client, owner, org))["balance"] == 3.4

    failing[0] = False
    r = await client.post(f"/v1/orgs/{org}/tasks/{task_id}/retry", headers=owner.headers)
    assert r.status_code == 202, r.text
    await orchestrator.drain()
    task = (await client.get(f"/v1/orgs/{org}/tasks/{task_id}", headers=owner.headers)).json()
    assert task["status"] == "completed"
    assert task["credits"] == 2.1  # only the summary step (one answer) was added
    w = await _credits(client, owner, org)
    assert (w["balance"], w["reserved"]) == (2.9, 0)
    assert sorted(t["amount"] for t in w["transactions"] if t["kind"] == "commit") == [0.5, 1.6]

    task_uuid, org_uuid = uuid.UUID(task_id), uuid.UUID(org)
    async with app_conn.transaction():
        await _as(app_conn, owner, org)
        # Settling the same run again (a crash and replay) charges nothing more.
        again = await app_conn.fetchval(
            "SELECT c2c.credit_settle_task($1, 2.1, $2, '{}'::jsonb)", task_uuid, f"task:{task_id}:settle:2"
        )
        assert again == 0
    async with app_conn.transaction():
        await _as(app_conn, owner, org)
        # The app role cannot write the ledger directly ...
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app_conn.execute(
                "INSERT INTO c2c.credit_transactions (org_id, kind, amount, balance_after, reserved_after,"
                " idempotency_key) VALUES ($1, 'grant', 100, 100, 0, 'free-money')",
                org_uuid,
            )
    async with app_conn.transaction():
        await _as(app_conn, owner, org)
        # ... nor the wallet ...
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app_conn.execute("UPDATE c2c.credit_wallets SET balance = 1000 WHERE org_id = $1", org_uuid)
    async with app_conn.transaction():
        # ... and nobody else can reserve or settle against this task.
        await _as(app_conn, TestUser("cr-stranger"), org)
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app_conn.fetchval("SELECT c2c.credit_reserve_task($1, 1, 0, 'steal')", task_uuid)
    assert (await _credits(client, owner, org))["balance"] == 2.9

    # Even the owner role cannot change or delete ledger rows.
    with pytest.raises(asyncpg.InsufficientPrivilegeError, match="append_only"):
        await admin_conn.execute("UPDATE c2c.credit_transactions SET amount = 0.001 WHERE org_id = $1", org_uuid)
    with pytest.raises(asyncpg.InsufficientPrivilegeError, match="append_only"):
        await admin_conn.execute("DELETE FROM c2c.credit_transactions WHERE org_id = $1", org_uuid)
    rows = await admin_conn.fetch(
        "SELECT details FROM c2c.credit_transactions WHERE task_id = $1 AND kind = 'commit'", task_uuid
    )
    assert all(json.loads(r["details"])["rates"]["units_per_credit"] == "100.0" for r in rows)


async def test_reconciliation_finds_a_wallet_that_differs_from_its_ledger(  # type: ignore[no-untyped-def]
    client, monkeypatch, database, app_conn, admin_conn
) -> None:
    """E8-7: after real use every wallet equals its ledger; one changed from outside is reported."""
    _fake(monkeypatch)
    owner = TestUser("rec-owner")
    org = await _org(client, owner, "Reconcile Co")
    assert (await _ask(client, owner, org)).status_code in (200, 201, 202)
    assert (await _credits(client, owner, org))["balance"] < 5  # credits were set aside, charged and freed
    org_uuid = uuid.UUID(org)

    async def differs() -> list[tuple[float, ...]]:
        rows = await admin_conn.fetch("SELECT * FROM c2c._credit_mismatches() WHERE org_id = $1", org_uuid)
        return [tuple(float(v) for v in list(r.values())[1:]) for r in rows]

    async def change(balance: int, reserved: int) -> None:
        await admin_conn.execute(
            "UPDATE c2c.credit_wallets SET balance = balance + $2, reserved = reserved + $3 WHERE org_id = $1",
            org_uuid,
            balance,
            reserved,
        )

    assert await differs() == []
    admin = await _staff(client, monkeypatch, database, "rec-admin", "platform_admin")
    try:
        real = (await _credits(client, owner, org))["balance"]
        await change(3, 1)
        assert await differs() == [(real + 3, real, 1, 0)]
        health = (await client.get("/v1/platform/admin/health", headers=admin.mfa_headers)).json()
        assert next(c for c in health["checks"] if c["name"] == "credits")["status"] == "mismatch"
        found = next(m for m in health["credit_mismatches"] if m["org_id"] == org)
        assert found["org_name"] == "Reconcile Co"
        assert (found["balance"], found["ledger_balance"], found["reserved"]) == (real + 3, real, 1)
        # It only reports: the wallet is left as it was found.
        assert (await _credits(client, owner, org))["balance"] == real + 3
        await change(-3, -1)
        assert await differs() == []
        health = (await client.get("/v1/platform/admin/health", headers=admin.mfa_headers)).json()
        assert org not in [m["org_id"] for m in health["credit_mismatches"]]
    finally:
        await cli.revoke(admin.email)

    # A client cannot run either check.
    for query in ("SELECT * FROM c2c.platform_credit_check()", "SELECT * FROM c2c._credit_mismatches()"):
        async with app_conn.transaction():
            await _as(app_conn, owner, org)
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await app_conn.fetch(query)
