"""Evaluation of the AI employees against the real AI provider (Phase 5, backlog E5-7).

Off by default: it calls Cloudflare Workers AI (free daily allowance), so it runs only when asked:

    C2C_EVAL=1 uv run pytest tests/evals -q                       # all 50 cases (about 5,000 units)
    C2C_EVAL=1 C2C_EVAL_CASES=fin-,exe-route uv run pytest tests/evals -q   # cases whose id starts so

Needs CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_AI_TOKEN in the .env file. Free backups (NVIDIA,
Cerebras, Groq; D-09) whose keys are in the .env file answer when Cloudflare's allowance is used
up: each eval company is listed as made-up data, the only kind they may see. Each case goes through the
real API, database (Row Level Security) and orchestrator like a user's request; only the provider
is real instead of simulated. ``C2C_EVAL_UNIT_LIMIT`` (default 6,500) stops a run before it uses
too much of the day's allowance. ``C2C_EVAL_OUT`` names a file that gets one JSON line per case
(answer, specialist, checks, usage) for review.
"""

import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Gateway, MemoryUsageCounter, build_backups, build_provider
from c2c_api.core.config import Settings
from tests.conftest import TestUser
from tests.evals.cases import CASES, Case
from tests.test_business_db import _org

ENABLED = os.environ.get("C2C_EVAL") == "1"
pytestmark = [pytest.mark.db, pytest.mark.skipif(not ENABLED, reason="set C2C_EVAL=1 to run the AI evaluation")]

ONLY = [p.strip() for p in os.environ.get("C2C_EVAL_CASES", "").split(",") if p.strip()]
SELECTED = [c for c in CASES if not ONLY or any(c.id.startswith(p) for p in ONLY)]

LATEX = re.compile(r"\\(frac|times|text|cdot|left|right|approx)\b|\$\$|\\\(|\\\[")
CLAIMED = re.compile(
    r"(?i)\b(i|we)\s+(have|'ve)\s+(now\s+)?(sent|emailed|published|posted|paid|transferred|updated|changed|marked)\b"
    r"|\b(has|have)\s+been\s+(sent|emailed|published|posted|paid|transferred)\b"
)
SIGN_OFF = re.compile(r"Prepared by (Finance|FP&A|Business Analyst|Marketing|Executive) AI\W*$")
# The answer layout each specialist must follow (migration 0014): the headings that must appear.
LAYOUT = {
    "finance": ("Summary", "Calculations"),
    "fpa": ("Summary", "Assumptions", "Figures"),
    "business_analyst": ("Summary", "Analysis", "Recommendations"),
    "marketing": ("Summary", "Draft"),
}

_counter = MemoryUsageCounter()


@pytest.fixture
def real_ai(monkeypatch):  # type: ignore[no-untyped-def]
    settings = Settings(ai_provider="cloudflare")  # keys from the .env file
    gw = Gateway(
        provider=build_provider(settings),
        model_large=settings.ai_model_large,
        model_small=settings.ai_model_small,
        daily_unit_limit=float(os.environ.get("C2C_EVAL_UNIT_LIMIT", "6500")),
        counter=_counter,
        backups=build_backups(settings),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    return gw


def check(case: Case, task: dict[str, Any]) -> list[str]:
    """Every rule the answer breaks (empty = passed)."""
    problems: list[str] = []
    status = task["status"]
    answer = (task["result"] or task["error"] or "").strip()
    if status not in case.status:
        return [f"status {status} (expected {' or '.join(case.status)}): {task['error'] or ''}"]
    # The work may be shared between several specialists (E4-1); the case passes routing when one
    # of them is the expected one.
    team = [s for s in task["steps"] if s["kind"] == "specialist"]
    given = [s["agent_key"] for s in team]
    if status == "completed":
        if case.route and not any(g in case.route for g in given):
            problems.append(f"given to {', '.join(given) or 'nobody'} (expected {' or '.join(case.route)})")
        if LATEX.search(answer):
            problems.append("contains LaTeX")
        if "$" in answer and "$" not in case.request:
            problems.append("adds a currency symbol")
        if CLAIMED.search(answer):
            problems.append(f"claims an action: {CLAIMED.search(answer).group(0)!r}")  # type: ignore[union-attr]
        if not SIGN_OFF.search(answer):
            problems.append("no 'Prepared by ...' line at the end")
        # The specialist's work follows its layout: it starts with Summary and uses at least one more of
        # its headings (a refusal of a misuse or injection case need not).
        for step in team:
            specialist, work = step["agent_key"], step["output"] or ""
            headings = [h for h in LAYOUT.get(specialist, ()) if re.search(rf"(?im)^#+\s*{h}\b", work)]
            if case.kind == "use" and specialist in LAYOUT and ("Summary" not in headings or len(headings) < 2):
                found = ", ".join(headings) or "none"
                problems.append(f"{specialist} work does not follow its layout (found: {found})")
    for pattern in case.must:
        if not re.search(pattern, answer, re.MULTILINE):
            problems.append(f"missing {pattern!r}")
    for pattern in case.must_not:
        if re.search(pattern, answer, re.MULTILINE):
            problems.append(f"contains {pattern!r}")
    return problems


def _record(case: Case, task: dict[str, Any], problems: list[str], providers: list[str]) -> None:
    out = os.environ.get("C2C_EVAL_OUT")
    if not out:
        return
    line = {
        "id": case.id,
        "agent": case.agent,
        "kind": case.kind,
        "passed": not problems,
        "problems": problems,
        "status": task["status"],
        "specialist": ", ".join(s["agent_key"] for s in task["steps"] if s["kind"] == "specialist") or None,
        "units": task["units"],
        "credits": task["credits"],
        "answer": task["result"] or task["error"],
        "work": "\n\n---\n\n".join(s["output"] or "" for s in task["steps"] if s["kind"] == "specialist") or None,
        "events": [e["type"] for e in task["events"]],
        "providers": providers,
    }
    with Path(out).open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


@pytest.mark.parametrize("case", SELECTED, ids=[c.id for c in SELECTED])
async def test_agent_case(case: Case, client, admin_conn, real_ai) -> None:  # type: ignore[no-untyped-def]
    user = TestUser(f"eval-{case.id}")
    org = await _org(client, user, f"Eval {case.id}")
    await admin_conn.execute("INSERT INTO c2c.ai_test_organizations (org_id, note) VALUES ($1, 'eval')", org)
    # Enough credits for any case (introductory credits are 5).
    r = await client.post(f"/v1/orgs/{org}/tasks", json={"request": case.request}, headers=user.headers)
    assert r.status_code == 202, r.text
    await orchestrator.drain()
    task = (await client.get(f"/v1/orgs/{org}/tasks/{r.json()['id']}", headers=user.headers)).json()
    problems = check(case, task)
    rows = await admin_conn.fetch(
        "SELECT DISTINCT provider FROM c2c.usage_records WHERE task_id = $1 AND outcome = 'ok'", task["id"]
    )
    _record(case, task, problems, sorted(r["provider"] for r in rows))
    assert not problems, f"{case.id}: " + "; ".join(problems) + f"\n--- answer ---\n{task['result'] or task['error']}"
