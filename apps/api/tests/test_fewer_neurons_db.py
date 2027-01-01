"""Fewer neurons a request (founder, 2026-12-30: "it should be like 100 or 120 not more"): the Executive
AI plans and combines on the small model, and the only specialist's work is the answer, without a
third model call. Two specialists are still combined."""

import json
from collections.abc import Sequence
from typing import Any

import pytest

from c2c_api.ai.providers import Message, ProviderUnavailable
from c2c_api.core.config import get_settings
from tests.conftest import TestUser
from tests.test_answer_checks_db import TABLE
from tests.test_business_db import _org
from tests.test_tasks_db import _act, _create, _get, _phase, _plan, _use

pytestmark = pytest.mark.db

WORK = "## Summary\nProfit is 30.\n\n## Calculations\n100 - 70 = 30"
WRONG = f"## Summary\nWebinar had the lowest cost per client at 250.\n\n## Calculations\n{TABLE}"
RIGHT = WRONG.replace(
    "Webinar had the lowest cost per client at 250", "The newsletter had the lowest cost per client at 150"
)


@pytest.fixture
def defaults(monkeypatch):  # type: ignore[no-untyped-def]
    """The settings real requests use (the other tests keep the old three-call flow)."""
    monkeypatch.setattr(get_settings(), "ai_single_answer_direct", True)
    monkeypatch.setattr(get_settings(), "ai_executive_tier", "small")


def _calls(fake, kind: str) -> list[dict[str, Any]]:  # type: ignore[no-untyped-def]
    return [c for c in fake.calls if _phase(c["json_schema"]) == kind]


async def test_one_specialist_answers_without_a_third_call(client, monkeypatch, defaults) -> None:  # type: ignore[no-untyped-def]
    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            return _act("final", answer=f"{WORK}\n\n**Prepared by Finance AI**")  # its own line is replaced
        return "A combined answer that should not be asked for."

    fake = _use(monkeypatch, responder)
    owner = TestUser("fn-direct")
    org = await _org(client, owner, "Direct Co")
    task = await _get(client, owner, org, (await _create(client, owner, org, "Revenue 100, costs 70: profit?"))["id"])

    assert task["status"] == "completed", task
    assert task["result"] == f"{WORK}\n\nPrepared by Finance AI"
    assert _calls(fake, "consolidate") == []  # two model calls, not three
    assert [(s["kind"], s["status"]) for s in task["steps"]] == [
        ("plan", "completed"),
        ("specialist", "completed"),
        ("consolidate", "completed"),
    ]
    assert task["steps"][2]["input_tokens"] == 0
    [plan] = _calls(fake, "plan")
    assert plan["model"] == "small"  # planning on the small model
    [act] = _calls(fake, "act")
    assert "goes straight to the person who asked" in act["messages"][-1].content


async def test_a_direct_answer_with_a_mistake_is_sent_back_once(client, monkeypatch, defaults) -> None:  # type: ignore[no-untyped-def]
    finals = iter([WRONG, RIGHT])

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        if _phase(schema) == "plan":
            return _plan("finance")
        return _act("final", answer=next(finals))

    fake = _use(monkeypatch, responder)
    owner = TestUser("fn-fixed")
    org = await _org(client, owner, "Fixed Co")
    task = await _get(client, owner, org, (await _create(client, owner, org, "Which channel was best?"))["id"])

    assert task["status"] == "completed", task
    assert task["result"] == f"{RIGHT.rstrip()}\n\nPrepared by Finance AI"
    acts = _calls(fake, "act")
    assert len(acts) == 2 and "This answer has mistakes" in acts[1]["messages"][-1].content


async def test_the_first_direct_answer_is_kept_when_the_correction_fails(client, monkeypatch, defaults) -> None:  # type: ignore[no-untyped-def]
    acts = iter([_act("final", answer=WRONG)])

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        if _phase(schema) == "plan":
            return _plan("finance")
        answer = next(acts, None)
        if answer is None:
            raise ProviderUnavailable("busy")
        return answer

    _use(monkeypatch, responder)
    owner = TestUser("fn-kept")
    org = await _org(client, owner, "Kept Co")
    task = await _get(client, owner, org, (await _create(client, owner, org, "Which channel was best?"))["id"])

    assert task["status"] == "completed", task
    assert task["result"] == f"{WRONG.rstrip()}\n\nPrepared by Finance AI"


async def test_two_specialists_are_still_combined_on_the_small_model(client, monkeypatch, defaults) -> None:  # type: ignore[no-untyped-def]
    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return json.dumps(
                {
                    "needs_input": False,
                    "question": "",
                    "assignments": [
                        {"agent": "finance", "instruction": "The budget", "after": []},
                        {"agent": "marketing", "instruction": "The campaign", "after": []},
                    ],
                }
            )
        if phase == "act":
            return _act("final", answer="## Summary\nDone.")
        return "Budget and campaign.\n\nPrepared by Finance AI and Marketing AI"

    fake = _use(monkeypatch, responder)
    owner = TestUser("fn-two")
    org = await _org(client, owner, "Two Co")
    task = await _get(client, owner, org, (await _create(client, owner, org, "A budget and a campaign plan"))["id"])

    assert task["status"] == "completed", task
    assert task["result"] == "Budget and campaign.\n\nPrepared by Finance AI and Marketing AI"
    [combine] = _calls(fake, "consolidate")
    assert combine["model"] == "small"
    assert all("goes straight to the person" not in c["messages"][-1].content for c in _calls(fake, "act"))
