"""Free AI backups (D-09) against a real PostgreSQL: they answer only for companies listed as
holding made-up data (0026); a real client's request never reaches them and ends with the plain
allowance message; usage records name the provider that answered; the app cannot list a company.
Synthetic data."""

from collections.abc import Sequence
from typing import Any

import asyncpg
import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Backup, Gateway, MemoryUsageCounter
from c2c_api.ai.providers import FakeProvider, Message, ProviderLimitReached
from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_tasks_db import _act, _create, _get, _phase, _plan

pytestmark = pytest.mark.db


class Limited(FakeProvider):
    """Cloudflare with its free allowance used up."""

    async def complete(self, messages: Sequence[Message], **kwargs: Any):  # type: ignore[no-untyped-def, override]
        self.calls.append({"messages": list(messages)})
        raise ProviderLimitReached("cloudflare: usage limit reached", status=429)


def _respond(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
    phase = _phase(schema)
    if phase == "plan":
        return _plan("finance")
    if phase == "act":
        return _act("final", answer="## Summary\nProfit is 30.\n\n## Calculations\n100 - 70 = 30")
    return "Profit is 30.\n\nPrepared by Finance AI"


def _use(monkeypatch) -> tuple[Limited, FakeProvider]:  # type: ignore[no-untyped-def]
    main = Limited(name="cloudflare")
    nvidia = FakeProvider(name="nvidia", allowed_for_client_data=False, responder=_respond)
    gw = Gateway(
        provider=main, model_large="cf-big", model_small="cf-small", daily_unit_limit=0,
        counter=MemoryUsageCounter(), backups=[Backup(nvidia, "openai/gpt-oss-120b", "openai/gpt-oss-20b")],
    )  # fmt: skip
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])
    return main, nvidia


async def test_backups_serve_only_made_up_data_companies(client, admin_conn, app_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("t-backup")
    org = await _org(client, owner, "Backup Co")

    # A real client (not listed): the backup is never called; a plain message.
    main, nvidia = _use(monkeypatch)
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "failed"
    assert task["error"] == "Today's free AI allowance is used up. Please try again tomorrow."
    assert nvidia.calls == [] and len(main.calls) == 3  # tried, then retried twice

    # Listed as made-up data: the backup answers, and the usage records say so.
    await admin_conn.execute("INSERT INTO c2c.ai_test_organizations (org_id, note) VALUES ($1, 'test')", org)
    main, nvidia = _use(monkeypatch)
    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "completed" and task["result"].startswith("Profit is 30.")
    rows = await admin_conn.fetch(
        "SELECT provider, model FROM c2c.usage_records WHERE task_id = $1 AND outcome = 'ok'", task["id"]
    )
    assert {r["provider"] for r in rows} == {"nvidia"} and len(rows) == 3

    # The app itself can never list a company.
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app_conn.execute("INSERT INTO c2c.ai_test_organizations (org_id) VALUES ($1)", org)
