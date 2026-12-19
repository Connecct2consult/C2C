"""Recovery of AI requests (E4-3) against a real PostgreSQL: a request whose run was interrupted
(the server stopped, simulated by cancelling the run) is picked up again from its first unfinished
step when its creator looks at it, at most MAX_RESUMES times, then marked failed with its credits
set free; and the pauses between attempts of a model call. Synthetic data."""

import asyncio
from collections.abc import Sequence
from typing import Any

import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Gateway, MemoryUsageCounter
from c2c_api.ai.providers import FakeProvider, Message, ProviderLimitReached, ProviderUnavailable
from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_tasks_db import _act, _create, _get, _phase, _plan

pytestmark = pytest.mark.db


def _fake(monkeypatch, stop: list[bool]) -> list[str]:  # type: ignore[no-untyped-def]
    """While stop[0] is true, the run is cancelled at the summary step, as if the server stopped."""
    calls: list[str] = []

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        calls.append(phase)
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            return _act("final", answer="## Summary\nIt is 30.")
        if stop[0]:
            raise asyncio.CancelledError
        return "Revenue grew by 30.\n\nPrepared by Finance AI"

    gw = Gateway(
        provider=FakeProvider(responder=responder, units_per_call=50.0),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])
    return calls


async def _age(admin_conn, task_id: str, minutes: int) -> None:  # type: ignore[no-untyped-def]
    """Makes the request look as if its last progress was this many minutes ago."""
    await admin_conn.execute(
        "UPDATE c2c.tasks SET updated_at = now() - make_interval(mins => $2) WHERE id = $1", task_id, minutes
    )


async def test_interrupted_request_continues_from_its_unfinished_step(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    stop = [True]
    calls = _fake(monkeypatch, stop)
    owner = TestUser("rec-resume")
    org = await _org(client, owner, "Recover Co")

    task_id = (await _create(client, owner, org))["id"]
    task = await _get(client, owner, org, task_id)
    assert task["status"] == "running" and calls == ["plan", "act", "consolidate"]

    # Not long enough without progress: still treated as running.
    await _age(admin_conn, task_id, 5)
    assert (await _get(client, owner, org, task_id))["status"] == "running"

    stop[0] = False
    await _age(admin_conn, task_id, 11)
    picked_up = await _get(client, owner, org, task_id)
    assert picked_up["status"] == "queued"
    resumed = [e["message"] for e in picked_up["events"] if e["type"] == "task.resumed"]
    assert resumed == ["The AI team was interrupted and is picking up where it left off."]
    await orchestrator.drain()
    done = await _get(client, owner, org, task_id)
    assert done["status"] == "completed" and done["result"].startswith("Revenue grew by 30.")
    # The finished plan and work were kept, not run again.
    assert calls == ["plan", "act", "consolidate", "consolidate"]
    assert (done["failure_kind"], done["can_retry"]) == (None, False)
    reserved = await admin_conn.fetchval("SELECT reserved FROM c2c.credit_wallets WHERE org_id = $1", org)
    assert reserved == 0


async def test_request_interrupted_again_and_again_is_marked_failed(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    stop = [True]
    calls = _fake(monkeypatch, stop)
    owner = TestUser("rec-fail")
    org = await _org(client, owner, "Recover Fail Co")

    task_id = (await _create(client, owner, org))["id"]
    for _ in range(orchestrator.MAX_RESUMES):
        await _age(admin_conn, task_id, 11)
        assert (await _get(client, owner, org, task_id))["status"] == "queued"
        await orchestrator.drain()
    assert calls.count("consolidate") == 1 + orchestrator.MAX_RESUMES

    await _age(admin_conn, task_id, 11)
    task = await _get(client, owner, org, task_id)
    assert task["status"] == "failed" and "interrupted several times" in task["error"]
    assert (task["failure_kind"], task["can_retry"]) == ("interrupted", True)
    assert [s["status"] for s in task["steps"]] == ["completed", "completed", "failed"]
    # The credits set aside are freed and only the finished steps are charged.
    reserved = await admin_conn.fetchval("SELECT reserved FROM c2c.credit_wallets WHERE org_id = $1", org)
    assert reserved == 0 and task["credits"] == 1.0  # plan and work: 100 units

    # It can be tried again and then finishes.
    stop[0] = False
    assert (await client.post(f"/v1/orgs/{org}/tasks/{task_id}/retry", headers=owner.headers)).status_code == 202
    await orchestrator.drain()
    assert (await _get(client, owner, org, task_id))["status"] == "completed"


def test_pauses_between_attempts_vary_and_are_longer_at_a_rate_limit() -> None:
    assert orchestrator.pause(0, None) == 0
    busy = [orchestrator.pause(2.0, ProviderUnavailable("busy")) for _ in range(200)]
    assert all(1.5 <= p <= 2.5 for p in busy) and len(set(busy)) > 1
    limited = [orchestrator.pause(2.0, ProviderLimitReached("429")) for _ in range(200)]
    assert all(7.5 <= p <= 12.5 for p in limited)
