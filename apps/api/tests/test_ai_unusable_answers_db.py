"""When Cloudflare cannot complete a task, NVIDIA finishes it, for made-up companies only (D-09,
founder 2026-12-25). Unusable answers do not use up what a company can afford, but they count towards
the fixed limit per request. Against a real PostgreSQL; synthetic data. 100 units are 1 credit, and
every company starts with 5."""

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import asyncpg
import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Backup, Gateway, MemoryUsageCounter
from c2c_api.ai.providers import Completion, FakeProvider, Message, ProviderUnavailable
from c2c_api.core.config import Settings, get_settings
from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_tasks_db import _act, _create, _get, _phase, _plan

pytestmark = pytest.mark.db

DONE = _act("final", answer="## Summary\nProfit is 30.\n\n## Calculations\n100 - 70 = 30")
TOOL = _act("tool", "calc.evaluate", "100 - 70")
CUT = ('{"action": "final", "answer": "## Summary and then', "length")


class Scripted(FakeProvider):
    """Plans for 150 units, then gives each scripted answer of the specialist: (text, how it
    ended, units), or an error. The last one repeats."""

    def __init__(self, name: str, work: list[Any], *, client_data: bool) -> None:
        super().__init__(name=name, allowed_for_client_data=client_data)
        self.work = work

    async def complete(self, messages: Sequence[Message], **kwargs: Any) -> Completion:  # type: ignore[override]
        phase = _phase(kwargs.get("json_schema"))
        text, ended, units = _plan("finance"), "stop", 150.0
        if phase == "consolidate":
            text, units = "Profit is 30.", 10.0
        elif phase == "act":
            step = self.work.pop(0) if len(self.work) > 1 else self.work[0]
            if isinstance(step, Exception):
                self.calls.append({"phase": phase, "messages": list(messages)})
                raise step
            text, ended, units = step
        done = await super().complete(messages, **kwargs)
        self.calls[-1]["phase"] = phase
        return replace(done, text=text, finish_reason=ended, units=units, simulated=False)

    def asked(self, phase: str = "act") -> list[list[Message]]:
        return [c["messages"] for c in self.calls if c["phase"] == phase]


def _use(monkeypatch: pytest.MonkeyPatch, *work: Any) -> tuple[Scripted, Scripted]:
    main = Scripted("cloudflare", list(work), client_data=True)
    nvidia = Scripted("nvidia", [(DONE, "stop", 0.0)], client_data=False)
    gw = Gateway(
        provider=main, model_large="cf-big", model_small="cf-small", daily_unit_limit=0,
        counter=MemoryUsageCounter(), backups=[Backup(nvidia, "nv-big", "nv-small")],
    )  # fmt: skip
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])
    return main, nvidia


async def _made_up(admin_conn: asyncpg.Connection, org: str) -> None:
    await admin_conn.execute("INSERT INTO c2c.ai_test_organizations (org_id, note) VALUES ($1, 'test')", org)


async def _again(client: Any, owner: TestUser, org: str, task: dict[str, Any]) -> dict[str, Any]:
    r = await client.post(f"/v1/orgs/{org}/tasks/{task['id']}/retry", headers=owner.headers)
    assert r.status_code == 202, r.text
    await orchestrator.drain()
    return await _get(client, owner, org, task["id"])


async def test_nvidia_finishes_what_cloudflare_cut_off(client, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("t-cutoff")
    org = await _org(client, owner, "Cut Off Co")
    await _made_up(admin_conn, org)
    # 1.5 for the plan and 4 for the unusable answer: more than the 5 credits the company has.
    main, nvidia = _use(monkeypatch, (*CUT, 400.0))
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "completed", task["error"]
    assert len(main.asked()) == 1 and len(nvidia.asked()) == 1
    assert "cut off" in nvidia.asked()[0][-1].content
    rows = await admin_conn.fetch(
        "SELECT provider, outcome, error_kind FROM c2c.usage_records WHERE task_id = $1 AND agent_key = 'finance'"
        " ORDER BY id", task["id"],
    )  # fmt: skip
    assert [tuple(r) for r in rows] == [("cloudflare", "invalid_answer", "cut_off"), ("nvidia", "ok", None)]
    wallet = await admin_conn.fetchrow("SELECT balance, reserved FROM c2c.credit_wallets WHERE org_id = $1", org)
    assert wallet["balance"] >= 0 and wallet["reserved"] == 0


async def test_nvidia_finishes_when_cloudflare_fails(client, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("t-cffails")
    org = await _org(client, owner, "Cloudflare Down Co")
    await _made_up(admin_conn, org)
    _main, nvidia = _use(monkeypatch, ProviderUnavailable("busy"))
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "completed", task["error"]
    assert len(nvidia.asked()) == 1


async def test_a_real_client_never_reaches_nvidia_and_try_again_works(client, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("t-realcut")
    org = await _org(client, owner, "Real Client Co")
    main, nvidia = _use(monkeypatch, (*CUT, 150.0))
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "failed" and task["failure_kind"] == "provider"
    # Asked again for a shorter answer; the reminder is not repeated.
    assert [sum("cut off" in m.content for m in asked) for asked in main.asked()] == [0, 1, 1]
    wallet = await admin_conn.fetchrow("SELECT balance, reserved FROM c2c.credit_wallets WHERE org_id = $1", org)
    assert (float(wallet["balance"]), wallet["reserved"]) == (3.5, 0)  # only the plan is charged

    # 6 credits of work so far, 4.5 of it unusable: trying again still gets its turn.
    main, second = _use(monkeypatch, (DONE, "stop", 50.0))
    task = await _again(client, owner, org, task)
    assert task["status"] == "completed", task["error"]
    assert len(main.asked()) == 1 and nvidia.calls == [] and second.calls == []


async def test_repeated_unusable_answers_reach_the_fixed_limit(client, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("t-badloop")
    org = await _org(client, owner, "Bad Answers Co")
    _use(monkeypatch, ("not json", "stop", 300.0))
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["failure_kind"] == "provider"  # 1.5 + 3 x 3 = 10.5 credits: over the limit of 10
    main, _nvidia = _use(monkeypatch, (DONE, "stop", 50.0))
    task = await _again(client, owner, org, task)
    assert task["failure_kind"] == "credit_cap" and main.calls == []


async def test_a_company_without_enough_credits_still_stops(client, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("t-broke")
    org = await _org(client, owner, "No Credits Co")
    await _made_up(admin_conn, org)
    # Usable work that costs more than the company has: stopped, and NVIDIA is not a way around it.
    main, nvidia = _use(monkeypatch, (TOOL, "stop", 400.0))
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["failure_kind"] == "limit" and "all the AI credits" in task["error"]
    assert len(main.asked()) == 1 and nvidia.calls == []
    # Nothing changed: trying again stops before any AI call. With more credits it finishes.
    main, _nvidia = _use(monkeypatch, (DONE, "stop", 50.0))
    task = await _again(client, owner, org, task)
    assert task["failure_kind"] == "limit" and main.calls == []
    await admin_conn.execute("SELECT c2c._credit_post($1, 'grant', 5, 'test-more', NULL, 'more', '{}')", org)
    task = await _again(client, owner, org, task)
    assert task["status"] == "completed", task["error"]

    # An empty balance is refused before any AI call, made-up company or not.
    await admin_conn.execute(
        "SELECT c2c._credit_post($1, 'adjust', -(SELECT balance FROM c2c.credit_wallets WHERE org_id = $1),"
        " 'test-zero', NULL, 'zero', '{}')", org,
    )  # fmt: skip
    main, nvidia = _use(monkeypatch, (DONE, "stop", 50.0))
    r = await client.post(f"/v1/orgs/{org}/tasks", json={"request": "How much profit?"}, headers=owner.headers)
    assert r.status_code == 402 and main.calls == [] and nvidia.calls == []


async def test_every_company_may_use_nvidia_while_the_switch_is_on(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("t-forall")
    org = await _org(client, owner, "Not Listed Co")
    _main, nvidia = _use(monkeypatch, ProviderUnavailable("busy"))
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "failed" and nvidia.calls == []  # off by default

    monkeypatch.setattr(get_settings(), "ai_backups_for_all", True)
    _main, nvidia = _use(monkeypatch, ProviderUnavailable("busy"))
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "completed" and len(nvidia.asked()) == 1


async def test_an_answer_without_its_other_headings_is_sent_back_once(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("t-headings")
    org = await _org(client, owner, "Headings Co")
    bare = _act("final", answer="## Summary\nProfit is 30.\n\n## Details\n100 - 70 = 30")
    main, _nvidia = _use(monkeypatch, (bare, "stop", 10.0), (DONE, "stop", 10.0))
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "completed" and len(main.asked()) == 2
    assert "layout" in main.asked()[1][-1].content
    assert "## Calculations" in next(s["output"] for s in task["steps"] if s["kind"] == "specialist")


def test_the_switch_is_refused_in_production() -> None:
    settings = {"environment": "production", "database_url": "postgresql+asyncpg://x", "redis_url": "redis://x"}
    assert Settings(**settings).ai_backups_for_all is False  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="AI_BACKUPS_FOR_ALL"):
        Settings(**settings, ai_backups_for_all=True)  # type: ignore[arg-type]
