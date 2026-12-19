"""Follow-up requests (E6-2) against a real PostgreSQL: a follow-up of your own finished request
carries the earlier questions and answers to the AI team and both pages show the conversation;
following up someone else's request, another company's, or an unfinished one is refused, by the
API and by the database itself; the context is shortened when long. Synthetic data."""

import uuid
from collections.abc import Sequence
from typing import Any

import asyncpg
import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Gateway, MemoryUsageCounter
from c2c_api.ai.providers import FakeProvider, Message
from tests.conftest import TestUser
from tests.test_business_db import _join, _org
from tests.test_tasks_db import _act, _get, _phase, _plan

pytestmark = pytest.mark.db


def _fake(monkeypatch, seen: dict[str, list[str]]) -> None:  # type: ignore[no-untyped-def]
    answers = iter(["Revenue grew by 25% (ANSWER-ONE).", "Costs fell by 10% (ANSWER-TWO).", "Done (ANSWER-THREE)."])

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        seen.setdefault(phase, []).append("\n".join(m.content for m in messages))
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            return _act("final", answer="## Summary\nWorked out.")
        return next(answers)

    gw = Gateway(
        provider=FakeProvider(responder=responder),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])


async def _ask(client, user: TestUser, org: str, request: str, follows: str | None = None) -> Any:  # type: ignore[no-untyped-def]
    body: dict[str, Any] = {"request": request}
    if follows:
        body["follows_task_id"] = follows
    r = await client.post(f"/v1/orgs/{org}/tasks", json=body, headers=user.headers)
    await orchestrator.drain()
    return r


async def test_follow_ups_carry_the_conversation(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    seen: dict[str, list[str]] = {}
    _fake(monkeypatch, seen)
    owner, colleague, stranger = TestUser("fu-owner"), TestUser("fu-colleague"), TestUser("fu-stranger")
    org = await _org(client, owner, "Follow Up Co")
    await _join(client, owner, org, colleague, "standard_employee")
    other_org = await _org(client, stranger, "Other Follow Up Co")

    first = await _ask(client, owner, org, "How did revenue change? QUESTION-ONE")
    assert first.status_code == 202, first.text
    first_id = first.json()["id"]
    assert (await _get(client, owner, org, first_id))["status"] == "completed"

    second = await _ask(client, owner, org, "And costs? QUESTION-TWO", follows=first_id)
    assert second.status_code == 202, second.text
    second_id = second.json()["id"]
    done = await _get(client, owner, org, second_id)
    assert done["status"] == "completed"
    assert done["follows_task_id"] == first_id
    assert [t["id"] for t in done["earlier"]] == [first_id]
    assert "context.conversation" in [e["type"] for e in done["events"]]
    # The AI team saw the earlier question and answer, then the follow-up.
    plan_text = seen["plan"][-1]
    assert "QUESTION-ONE" in plan_text and "ANSWER-ONE" in plan_text and "QUESTION-TWO" in plan_text
    assert plan_text.index("QUESTION-ONE") < plan_text.index("QUESTION-TWO")
    # The first request lists its follow-up.
    assert [t["id"] for t in (await _get(client, owner, org, first_id))["follow_ups"]] == [second_id]

    # A third turn sees both earlier turns, oldest first.
    third = await _ask(client, owner, org, "Summarise both QUESTION-THREE", follows=second_id)
    third_id = third.json()["id"]
    text = seen["plan"][-1]
    assert text.index("QUESTION-ONE") < text.index("QUESTION-TWO") < text.index("QUESTION-THREE")
    assert "ANSWER-TWO" in text
    assert [t["id"] for t in (await _get(client, owner, org, third_id))["earlier"]] == [first_id, second_id]

    # Refused: someone else's request (looks missing), another company's, an unknown one.
    assert (await _ask(client, colleague, org, "Me too please", follows=first_id)).status_code == 404
    assert (await _ask(client, stranger, other_org, "Me too please", follows=first_id)).status_code == 404
    assert (await _ask(client, owner, org, "Unknown one", follows=str(uuid.uuid4()))).status_code == 404

    # Refused: a request that has not finished.
    await admin_conn.execute("UPDATE c2c.tasks SET status = 'failed' WHERE id = $1", uuid.UUID(third_id))
    assert (await _ask(client, owner, org, "Follow a failed one", follows=third_id)).status_code == 409

    # The database refuses it too, even without the API's checks (as the app's role).
    colleague_id = await admin_conn.fetchval("SELECT id FROM c2c.users WHERE email = $1", colleague.email)
    with pytest.raises(asyncpg.PostgresError, match="follow_up_not_allowed"):
        await admin_conn.execute(
            "INSERT INTO c2c.tasks (org_id, created_by, title, request, status, follows_task_id)"
            " VALUES ($1, $2, 'x', 'sneaky follow-up', 'queued', $3)",
            uuid.UUID(org), colleague_id, uuid.UUID(first_id),
        )  # fmt: skip


def test_long_conversations_are_shortened() -> None:
    long = "x" * 5000
    text = orchestrator.with_conversation("NEW", [(f"OLD-{i} " + long, "A" * 5000) for i in range(5)])
    assert text.endswith("NEW")
    assert len(text) < orchestrator.CONVERSATION_CHARS + 500
    assert "OLD-4" in text and "OLD-0" not in text  # the newest turns are kept
    assert orchestrator.with_conversation("NEW", []) == "NEW"
