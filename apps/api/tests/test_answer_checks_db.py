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


TOTALS = """| Channel | Spend | Clients | Cost per client | Profit after costs |
|---|---|---|---|---|
| Ads | 2,400 | 6 | 400 | 600 |
| Search | 1,800 | 3 | 600 | -300 |
| Overall | 4,200 | {clients} | 466.7 | 300 |
"""


def test_a_total_that_does_not_add_up_is_found() -> None:
    [problem] = problems("How did we do?", TOTALS.format(clients=200))
    assert '200 for "Clients"' in problem and "add up to 9" in problem
    assert problems("How did we do?", TOTALS.format(clients=9)) == []  # cost per client is not added up


@pytest.mark.parametrize(
    "table",
    [
        "| Item | Amount |\n|---|---|\n| Sales | 900 |\n| Costs | 400 |\n| Total costs | 400 |",  # not a grand total
        "| Item | Amount |\n|---|---|\n| A | 9 |\n| B | 4 |\n| Total A and B | 13 |\n| Total | 13 |",  # has a subtotal
        "| Month | Profit |\n|---|---|\n| May | 33.3 |\n| June | 33.3 |\n| July | 33.3 |\n| Total | 100 |",  # rounding
        "| Month | Profit margin |\n|---|---|\n| May | 10 |\n| June | 20 |\n| Total | 15 |",
        "| Channel | Clients |\n|---|---|\n| Ads | 9 |\n| Search | [add figure] |\n| Total | 12 |",
    ],
)
def test_other_totals_are_left_alone(table: str) -> None:
    assert problems("How did we do?", table) == []


def test_a_rise_that_is_a_fall_is_found() -> None:
    [problem] = problems("Plan it.", "LinkedIn ads would rise from 2,400 to 2,000.")
    assert "goes down" in problem
    assert len(problems("Plan it.", "Cut the search budget from 500 to 800.")) == 1
    for fine in (
        "Spend would rise from 300 to 1,000.",
        "Reduce the budget from 1,600 to 500.",
        "Sales grew from 900 to 1.2 million.",
        "Change spend from 2,400 to 2,000.",
        "The rate rose from 5% to 7%.",
    ):
        assert problems("Plan it.", fine) == []


SPLIT = """| Channel | Spend | Clients |
|---|---|---|
| Ads | 2,400 | 6 |
| Newsletter | 300 | 2 |

| Channel | {heading} | Reason |
|---|---|---|
| Ads | 2,000 | Made a profit |
| **Newsletter** | {spend} | {reason} |

{said}
"""
NAMED = "Newsletter goes from 300 to 1,000. Results may not hold at that size, so test 500 first."
GENERAL = "If you more than double any channel, results may not hold at that size; start with a smaller test."


def _split(heading: str = "Suggested spend", spend: str = "1,000", reason: str = "Low cost", said: str = "") -> str:
    return SPLIT.format(heading=heading, spend=spend, reason=reason, said=said)


@pytest.mark.parametrize(
    "answer",
    [
        _split(said=GENERAL),  # the founder's question, 2026-12-25: warned in general, the channel not named
        _split(heading="Proposed spend next month", spend="1,000 (17%)"),
        _split(heading="Recommended budget", spend="601"),
    ],
)
def test_a_big_jump_in_spending_is_named(answer: str) -> None:
    [problem] = problems("How should we split it?", answer)
    assert "newsletter from 300 to" in problem and "ads" not in problem


PAST = "| Channel | Spend |\n|---|---|\n| Ads | 2,400 |\n| Newsletter | 300 |\n\n"


def test_a_big_jump_in_a_list_is_named_too() -> None:
    split = PAST + "## Suggested split for next month\n\n- Ads: 2,000\n- **Newsletter**: 1,000 (cheapest)\n\n"
    [problem] = problems("How should we split it?", split + GENERAL)
    assert "newsletter from 300 to 1,000" in problem
    # A calculation that happens to hold both figures does not name the jump.
    assert len(problems("How should we split it?", f"- Newsletter: 1,300 - 300 = 1,000\n\n{split}{GENERAL}")) == 1
    assert problems("How should we split it?", split + NAMED) == []
    assert problems("How did we do?", PAST + "Profit by channel:\n\n- Ads: 600\n- Newsletter: 700\n") == []


def test_a_named_jump_still_needs_a_caution() -> None:
    [problem] = problems("How should we split it?", _split(said="Raise the newsletter from 300 to 1,000."))
    assert "may not hold" in problem


@pytest.mark.parametrize(
    "answer",
    [
        _split(said=NAMED),
        _split(reason="Up from 300 to 1,000: a first test at 500 is safer"),
        _split(spend="600"),  # exactly double is not more than double
        _split(heading="Suggested time"),
        _split(heading="Proposed share of budget"),
        _split(spend="[add figure]"),
    ],
)
def test_other_spending_advice_is_left_alone(answer: str) -> None:
    assert problems("How should we split it?", answer) == []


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


def test_a_currency_sign_the_person_never_used_is_found() -> None:
    asked = "Each new client brings us 300 profit. Write a LinkedIn post."
    [problem] = problems(asked, "Join us: we turned 10 clients into $3,000 profit.")
    assert "currency sign $" in problem
    assert problems(asked, "Join us: we turned 10 clients into 3,000 profit.") == []
    assert problems("Ads cost $900. Which channel is best?", "Ads cost $900.") == []  # their own sign
    assert problems("Rent is 800.", "Rent is £800 and €20.")[0].startswith("You wrote the currency sign £ and €")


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
