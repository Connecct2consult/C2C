"""The app's own check of a final answer (ai/answer_checks.py; founder, 2026-12-25)."""

import pytest

from c2c_api.ai.answer_checks import problems
from c2c_api.ai.providers import ProviderUnavailable
from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_tasks_db import _act, _create, _get, _phase, _plan, _use

TABLE = """Results.

| Channel | Spend | Cost per lead | Cost per client | Lead-to-client rate |
|---|---|---|---|---|
| Ads | 2,400 | 40 | 400 | 10.0% |
| **Newsletter** | 300 | 15 | 150 | 10.0 percent |
| Webinar | 1,500 | 50 | 250 | 20.0% |
| Overall | 4,200 | 9 | 90 | 1% |
"""
INVITE = "Write a LinkedIn post inviting small business owners to our next webinar."


@pytest.mark.parametrize(
    "claim",
    [
        "Webinar had the lowest cost per client at 250.",
        "Ads: **highest** cost per lead (40).",
        "The webinar did well, with a 20% rate and the cheapest cost per client.",
        "- Webinar: 2,000. Best rate, and the lowest cost per client at 150.",  # the figure was changed, not the claim
        "| Webinar | 2,000 | Lowest cost per client (250) |",
    ],
)
def test_a_wrong_extreme_is_found(claim: str) -> None:
    [problem] = problems("Which was best?", f"{TABLE}\n{claim}")
    assert "in your own table the" in problem and "do not change the figures" in problem


@pytest.mark.parametrize(
    "claim",
    [
        "The newsletter had the lowest cost per client at 150.",
        "Webinar had the highest lead-to-client rate at 20.0%.",
        "The newsletter beat the webinar: the lowest cost per client.",  # two rows named: not certain
        "Ads had the second lowest cost per lead at 40.",  # the overall row is not compared
        "Ads had the highest risk at 3.",  # not a column
        "Start with the lowest spend.",
    ],
)
def test_a_right_or_unknown_claim_is_left_alone(claim: str) -> None:
    assert problems("Which was best?", f"{TABLE}\n{claim}") == []


def test_no_table_no_claim_check() -> None:
    assert problems("Which was best?", "Webinar had the lowest cost per client at 250.") == []


def test_an_invitation_needs_date_time_and_link() -> None:
    [problem] = problems(INVITE, "Join our webinar. Register: [registration link]")
    assert "[date], [time]" in problem and "[link]" not in problem
    assert problems(INVITE, "Join us on [date and time]: [link]") == []
    assert problems(INVITE.replace("next webinar", "webinar on Friday at 3pm"), "Join us on Friday at 3pm.") == []
    assert problems("How did our webinar do?", "It did well.") == []


def test_spending_advice_from_one_month_says_so() -> None:
    asked = "Last month flyers cost 200 and got 2 clients. How should we split 5,000 next month?"
    [problem] = problems(asked, "Put 3,000 into flyers and 2,000 into ads.")
    assert "single month" in problem
    assert problems(asked, "Put 3,000 into flyers. This rests on a single month and only 2 clients.") == []
    assert problems("Last month rent was 200. What is it in a year?", "2,400") == []


def test_profit_is_not_called_revenue() -> None:
    asked = "Each new client brings us 500 profit. Which channel made money?"
    table = "| Channel | Revenue from clients |\n|---|---|\n| Ads | 3,000 |"
    assert len(problems(asked, table)) == 1
    assert problems(asked + " Our revenue was 9,000.", table) == []
    assert problems("We sell 40 at a price of 75. How do we reach 500 profit?", table) == []
    assert problems(asked, "It would help to know your monthly revenue.") == []


def _script(*finals: object):  # type: ignore[no-untyped-def]
    left = list(finals)
    seen: list[list] = []

    def answer(messages, schema):  # type: ignore[no-untyped-def]
        phase = _phase(schema)
        if phase == "plan":
            return _plan()
        if phase == "act":
            return _act("final", answer="## Summary\nDone.")
        seen.append(messages)
        final = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(final, Exception):
            raise final
        return final

    return answer, seen


WRONG = f"{TABLE}\nWebinar had the lowest cost per client at 250.\n\nPrepared by Finance AI"
RIGHT = WRONG.replace(
    "Webinar had the lowest cost per client at 250", "The newsletter had the lowest cost per client at 150"
)


async def _ask(client, monkeypatch, name: str, *finals: object):  # type: ignore[no-untyped-def]
    answer, seen = _script(*finals)
    _use(monkeypatch, answer)
    owner = TestUser(name)
    org = await _org(client, owner, f"{name} Co")
    return await _get(client, owner, org, (await _create(client, owner, org))["id"]), seen


@pytest.mark.db
async def test_a_faulty_answer_is_sent_back_once_with_the_problem(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    task, seen = await _ask(client, monkeypatch, "ac-fixed", WRONG, RIGHT)
    assert task["status"] == "completed" and task["result"] == RIGHT
    assert len(seen) == 2 and "the lowest cost per client is 150, for newsletter" in seen[1][-1].content


@pytest.mark.db
async def test_a_good_answer_is_not_sent_back(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    task, seen = await _ask(client, monkeypatch, "ac-good", RIGHT)
    assert task["result"] == RIGHT and len(seen) == 1


@pytest.mark.db
async def test_the_first_answer_is_kept_when_the_correction_fails(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    task, _ = await _ask(client, monkeypatch, "ac-down", WRONG, ProviderUnavailable("busy"))
    assert task["status"] == "completed" and task["result"] == WRONG
    task, seen = await _ask(client, monkeypatch, "ac-same", WRONG, WRONG)
    assert task["result"] == WRONG and len(seen) == 2  # asked once more, never in a loop
