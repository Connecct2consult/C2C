"""Evaluation of the AI employees against the real AI provider (Phase 5, backlog E5-7).

Off by default: it calls Cloudflare Workers AI (free daily allowance), so it runs only when asked.
Runs are kept cheap (founder, 2026-12-22):

    C2C_EVAL=1 uv run pytest tests/evals -q          # routine run: small model, only cases that failed
                                                     # last time or changed since they passed
    C2C_EVAL=1 C2C_EVAL_CASES=fin-,exe-route uv run pytest tests/evals -q   # cases whose id starts so
    C2C_EVAL=1 C2C_EVAL_ALL=1 ...                    # every selected case, passed or not
    C2C_EVAL=1 C2C_EVAL_FINAL=1 ...                  # final check: every case, each step on the model
                                                     # its AI employee really uses (large ones too)

* Routine runs give every step the small model; only a final check uses the large one.
* A case is skipped when it passed before with the same fingerprint: the case itself, the AI code
  (src/c2c_api/ai) and every migration that sets the AI employees up.
* One daily counter for all runs on this computer (a file, ``C2C_EVAL_STATE``, default
  ~/.c2c-eval-state.json): about 3,000 units a UTC day (``C2C_EVAL_UNIT_LIMIT``). Past it, our
  own stop sends calls to the free backups; when no provider is left, the run stops.
* The run stops at the first case that ends with "allowance used up".

Needs CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_AI_TOKEN in the .env file. Free backups (NVIDIA,
Cerebras, Groq; D-09) whose keys are in the .env file answer when Cloudflare's allowance is used
up: each eval company is listed as made-up data, the only kind they may see. Each case goes through the
real API, database (Row Level Security) and orchestrator like a user's request; only the provider
is real instead of simulated. ``C2C_EVAL_OUT`` names a file that gets one JSON line per case
(answer, specialist, checks, usage) for review.
"""

import datetime as dt
import hashlib
import json
import os
import re
from dataclasses import astuple
from pathlib import Path
from typing import Any

import pytest

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Backup, Gateway, build_backups, build_provider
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

FINAL = os.environ.get("C2C_EVAL_FINAL") == "1"
RUN_ALL = FINAL or os.environ.get("C2C_EVAL_ALL") == "1"
STATE = Path(os.environ.get("C2C_EVAL_STATE") or Path.home() / ".c2c-eval-state.json")
UNIT_LIMIT = float(os.environ.get("C2C_EVAL_UNIT_LIMIT", "3000"))
API_ROOT = Path(__file__).resolve().parents[2]


def _today() -> str:
    return dt.datetime.now(dt.UTC).date().isoformat()


def _load() -> dict[str, Any]:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))  # type: ignore[no-any-return]
    except (OSError, ValueError):
        return {}


def _save(state: dict[str, Any]) -> None:
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")


class SharedDailyCounter:
    """The units every eval run on this computer used today (UTC), kept in the state file."""

    async def used_today(self) -> float:
        return float(_load().get("units", {}).get(_today(), 0.0))

    async def add(self, units: float) -> None:
        state = _load()
        used = float(state.get("units", {}).get(_today(), 0.0))
        state["units"] = {_today(): used + units}  # earlier days are dropped
        _save(state)


def _setup_fingerprint() -> str:
    """Changes when the AI code or the AI employees' set-up (prompts, tools) changes."""
    h = hashlib.sha256()
    versions = API_ROOT / "migrations/versions"
    files = sorted((API_ROOT / "src/c2c_api/ai").glob("*.py"))
    files += sorted(p for p in versions.glob("*.py") if "c2c.agent" in p.read_text(encoding="utf-8"))
    for f in files:
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


SETUP = _setup_fingerprint()


def fingerprint(case: Case) -> str:
    return hashlib.sha256((repr(astuple(case)) + SETUP).encode()).hexdigest()[:16]


def _passed_before(case: Case) -> bool:
    return bool(_load().get("passed", {}).get(case.id) == fingerprint(case))


def _remember(case: Case, passed: bool) -> None:
    state = _load()
    done = state.setdefault("passed", {})
    if passed:
        done[case.id] = fingerprint(case)
    else:
        done.pop(case.id, None)
    _save(state)


_counter = SharedDailyCounter()


@pytest.fixture
def real_ai(monkeypatch):  # type: ignore[no-untyped-def]
    settings = Settings(ai_provider="cloudflare")  # keys from the .env file
    gw = Gateway(
        provider=build_provider(settings),
        # Routine runs: the small model for every step; the large one only in a final check.
        model_large=settings.ai_model_large if FINAL else settings.ai_model_small,
        model_small=settings.ai_model_small,
        daily_unit_limit=UNIT_LIMIT,
        counter=_counter,
        backups=[b if FINAL else Backup(b.provider, b.model_small, b.model_small) for b in build_backups(settings)],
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
    if not RUN_ALL and _passed_before(case):
        pytest.skip("passed before and unchanged (C2C_EVAL_ALL=1 runs it again)")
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
    _remember(case, not problems)
    if task["status"] == "failed" and task["error"] == orchestrator.ALLOWANCE_USED_UP:
        pytest.exit(f"{case.id}: today's AI allowance is used up; the run stops here", returncode=1)
    assert not problems, f"{case.id}: " + "; ".join(problems) + f"\n--- answer ---\n{task['result'] or task['error']}"
