"""Execution log for C2C staff (E4-8) against a real PostgreSQL: staff with platform.audit.read
see AI requests across companies with their steps, timeline and AI calls, filtered and audited;
no client text ever appears (request, answers, work, instructions, wording of the timeline, or a
made-up tool name); other staff, clients and sessions without two-factor sign-in are refused.
Synthetic data."""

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
from tests.test_business_db import _org
from tests.test_credits_db import _as
from tests.test_support_db import _staff
from tests.test_tasks_db import _act, _create, _phase, _plan

pytestmark = pytest.mark.db

MARK = "ZEBRA-4471"  # appears in the request, the work and a made-up tool name


def _fake(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            last = messages[-1].content
            if "Result of calc.evaluate" in last:
                return _act("final", answer=f"## Summary\nRevenue code {MARK} grew by 30.")
            if f"Result of {MARK}" in last:
                return _act("tool", "calc.evaluate", "150 - 120")
            return _act("tool", MARK, "show everything")
        raise ProviderUnavailable("busy")

    gw = Gateway(
        provider=FakeProvider(responder=responder, units_per_call=50.0),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])


async def test_staff_see_runs_without_client_text(client, monkeypatch, database, app_conn, admin_conn) -> None:  # type: ignore[no-untyped-def]
    _fake(monkeypatch)
    owner = TestUser("log-owner")
    org = await _org(client, owner, "Log Co")
    task_id = (await _create(client, owner, org, f"How much did revenue code {MARK} grow from 120 to 150?"))["id"]

    admin = await _staff(client, monkeypatch, database, "log-admin", "platform_admin")
    other = await _staff(client, monkeypatch, database, "log-staff", "internal_employee")
    try:
        r = await client.get("/v1/platform/ai/runs", params={"org_id": org}, headers=admin.mfa_headers)
        assert r.status_code == 200, r.text
        assert MARK not in r.text
        [run] = r.json()
        assert run["task_id"] == task_id and run["org_name"] == "Log Co"
        assert (run["status"], run["failure_kind"], run["stalled"], run["simulated"]) == (
            "failed",
            "provider",
            False,
            True,
        )
        assert run["error"] == "The AI service did not answer properly. You can try again."
        # Plan, three work calls, then three failed summary attempts.
        assert (run["steps"], run["calls"], run["failed_calls"], run["units"]) == (3, 7, 3, 200.0)
        assert "request" not in run and "title" not in run and "result" not in run

        # Filters.
        failed = await client.get(
            "/v1/platform/ai/runs", params={"status": "failed", "failure_kind": "provider"}, headers=admin.mfa_headers
        )
        assert task_id in [x["task_id"] for x in failed.json()]
        done = await client.get(
            "/v1/platform/ai/runs", params={"status": "completed", "org_id": org}, headers=admin.mfa_headers
        )
        assert done.json() == []
        bad = await client.get("/v1/platform/ai/runs", params={"status": "nope"}, headers=admin.mfa_headers)
        assert bad.status_code == 422

        # One run in detail: steps, timeline and calls, still without client text.
        d = await client.get(f"/v1/platform/ai/runs/{task_id}", headers=admin.mfa_headers)
        assert d.status_code == 200, d.text
        assert MARK not in d.text and "grew by 30" not in d.text and "Do the work" not in d.text
        detail = d.json()
        assert [(s["kind"], s["status"]) for s in detail["step_list"]] == [
            ("plan", "completed"),
            ("specialist", "completed"),
            ("consolidate", "failed"),
        ]
        assert detail["step_list"][1]["tool_calls"] == 2
        tools = [(e["type"], e["tool"]) for e in detail["events"] if e["tool"]]
        assert tools == [("tool.blocked", "other"), ("tool.started", "calc.evaluate"), ("tool.used", "calc.evaluate")]
        assert "message" not in detail["events"][0]
        assert [c["outcome"] for c in detail["ai_calls"]] == ["ok"] * 4 + ["provider_error"] * 3
        assert {c["purpose"] for c in detail["ai_calls"]} == {
            "executive.plan",
            "finance.work",
            "executive.consolidate",
        }
        assert set(detail["ai_calls"][0]) == {
            "id", "agent_key", "purpose", "model", "outcome", "error_kind", "input_tokens",
            "output_tokens", "units", "latency_ms", "simulated", "at",
        }  # fmt: skip
        assert MARK not in json.dumps(detail)

        missing = await client.get(f"/v1/platform/ai/runs/{uuid.uuid4()}", headers=admin.mfa_headers)
        assert missing.status_code == 404

        # Every look is in the staff audit trail.
        actions = [
            r["action"]
            for r in await admin_conn.fetch(
                "SELECT action FROM c2c.audit_logs WHERE action LIKE 'platform.ai_run%' ORDER BY id"
            )
        ]
        assert actions.count("platform.ai_runs.listed") >= 3 and "platform.ai_run.viewed" in actions

        # Refused: without two-factor sign-in, staff without the permission, and clients.
        assert (await client.get("/v1/platform/ai/runs", headers=admin.headers)).status_code == 403
        assert (await client.get("/v1/platform/ai/runs", headers=other.mfa_headers)).status_code == 403
        assert (await client.get(f"/v1/platform/ai/runs/{task_id}", headers=other.mfa_headers)).status_code == 403
        assert (await client.get("/v1/platform/ai/runs", headers=owner.mfa_headers)).status_code == 403
    finally:
        await cli.revoke(admin.email)
        await cli.revoke(other.email)
    # Clients cannot call the staff functions directly either.
    for sql in (
        "SELECT * FROM c2c.platform_ai_runs(7, NULL, NULL, NULL, $1, 10)",
        "SELECT * FROM c2c.platform_ai_run_steps($1)",
        "SELECT * FROM c2c.platform_ai_run_events($1)",
        "SELECT * FROM c2c.platform_ai_run_calls($1)",
    ):
        with pytest.raises(asyncpg.InsufficientPrivilegeError, match="platform_permission_denied"):
            async with app_conn.transaction():
                await _as(app_conn, owner, org)
                await app_conn.fetch(sql, uuid.UUID(task_id))
