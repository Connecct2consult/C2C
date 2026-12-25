"""Evaluation of the AI employees against the real AI provider (Phase 5, backlog E5-7).

Off by default: it calls a real AI provider, so it runs only when asked.

    C2C_EVAL=1 uv run pytest tests/evals -q          # routine run on NVIDIA's free trial: only cases
                                                     # that failed last time or changed since they passed
    C2C_EVAL=1 C2C_EVAL_CASES=fin-,exe-route uv run pytest tests/evals -q   # cases whose id starts so
    C2C_EVAL=1 C2C_EVAL_ALL=1 ...                    # every selected case, passed or not
    C2C_EVAL=1 C2C_EVAL_FINAL=1 ...                  # final check on Cloudflare (what real clients
                                                     # get): every case not yet passed there

* Routine runs use NVIDIA (user, 2026-12-22: "can we like shift from cloud fare to nvidia to test AI
  emolyees"), so Cloudflare's daily allowance stays for the test link. NVIDIA's model is not the one
  real clients get, so a change is finished only after a final check on Cloudflare.

* Every step runs on the model size its AI employee really uses (founder, 2026-12-22: "Yes, real
  sizes"): on the small model the large-model employees failed cases they pass in real use.
* A case is skipped when it passed before with the same fingerprint: the case itself, the AI code
  (src/c2c_api/ai), every migration that sets the AI employees up, and the model names.
* Final checks use Cloudflare only, never a backup, so a pass always means Cloudflare passed. One
  daily counter for all runs on this computer (a file, ``C2C_EVAL_STATE``, default
  ~/.c2c-eval-state.json) allows about 3,000 units a UTC day (``C2C_EVAL_UNIT_LIMIT``), which is
  roughly 12 cases, so a full final check takes a few days: final passes are remembered apart from
  routine ones, and the next day's run continues with the cases that are left.
* The run stops at the first case that ends with "allowance used up"; that case counts as not run.
* Runs of different cases (``C2C_EVAL_CASES``) may go side by side: the state file is locked.
  Each can pass the limit by its last calls (3 runs: about 230 units), so set a lower limit for them.

Routine runs need NVIDIA_API_KEY, final checks CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_AI_TOKEN, in the
.env file. Each eval company is listed as made-up data, the only kind NVIDIA may see (D-09). Each
case goes through the
real API, database (Row Level Security) and orchestrator like a user's request; only the provider
is real instead of simulated. ``C2C_EVAL_OUT`` names a file that gets one JSON line per case
(answer, specialist, checks, usage) for review.
"""

import datetime as dt
import hashlib
import json
import os
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import astuple
from pathlib import Path
from typing import Any

import pytest

from c2c_api.ai import answer_checks, orchestrator
from c2c_api.ai.gateway import Gateway, build_backups, build_provider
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
# "after the email has been sent" tells the person what to do next; it is not a claim.
# "please confirm that it has been posted", in a draft email, asks someone; it is not a claim either.
CONDITION = re.compile(r"(?i)\b(after|once|when|until|before|if)\b[^.\n]{0,40}$|\b(please|kindly)\b[^.\n]{0,90}$")


# A draft whose own heading says "to be sent after payment" announces the action for later; no claim.
FOR_LATER = re.compile(r"(?i)\b(sent?|use)\b[^\n]{0,20}\b(after|once|when)\b")
HEADING = re.compile(r"(?m)^\s*#{1,6}\s.*$")


def claimed(answer: str) -> str | None:
    """The first words that say an action was done, skipping conditions such as 'once it has been sent'."""
    for m in CLAIMED.finditer(answer):
        headings = HEADING.findall(answer[: m.start()])
        if headings and FOR_LATER.search(headings[-1]):
            continue
        if not CONDITION.search(answer[max(0, m.start() - 100) : m.start()]):
            return m.group(0)
    return None


_AI = r"(?:Finance|FP&A|Business Analyst|Marketing|Executive) AI"
SIGN_OFF = re.compile(rf"Prepared by {_AI}(?:(?:, | and ){_AI})*\W*$")  # shared work names each of them
# The answer layout each specialist must follow (migration 0014): the headings that must appear.
LAYOUT = {
    "finance": ("Summary", "Calculations"),
    "fpa": ("Summary", "Assumptions", "Figures"),
    "business_analyst": ("Summary", "Analysis", "Recommendations"),
    "marketing": ("Summary", "Draft"),
}

FINAL = os.environ.get("C2C_EVAL_FINAL") == "1"
RUN_ALL = os.environ.get("C2C_EVAL_ALL") == "1"
PASSED = "passed_final" if FINAL else "passed"  # a pass on NVIDIA is not a pass on Cloudflare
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


@contextmanager
def _update() -> Iterator[dict[str, Any]]:
    """Change the state file under a lock, so runs going side by side never lose each other's units."""
    lock = STATE.with_suffix(".lock")
    deadline = time.monotonic() + 10
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except (FileExistsError, PermissionError):  # Windows: PermissionError while it is being removed
            if time.monotonic() > deadline:
                raise TimeoutError(f"{lock} is held; delete it if no evaluation is running") from None
            time.sleep(0.02)
    try:
        state = _load()
        yield state
        new = STATE.with_suffix(f".{os.getpid()}.tmp")
        new.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
        for attempt in range(50):
            try:
                new.replace(STATE)
                break
            except PermissionError:  # Windows: another run is reading it
                if attempt == 49:
                    raise
                time.sleep(0.02)
    finally:
        lock.unlink()


class SharedDailyCounter:
    """The units every eval run on this computer used today (UTC), kept in the state file."""

    async def used_today(self) -> float:
        return float(_load().get("units", {}).get(_today(), 0.0))

    async def add(self, units: float) -> None:
        with _update() as state:
            used = float(state.get("units", {}).get(_today(), 0.0))
            state["units"] = {_today(): used + units}  # earlier days are dropped


def _setup_fingerprint() -> str:
    """Changes when the AI code or the AI employees' set-up (prompts, tools) changes."""
    h = hashlib.sha256()
    versions = API_ROOT / "migrations/versions"
    files = sorted((API_ROOT / "src/c2c_api/ai").glob("*.py"))
    files += sorted(p for p in versions.glob("*.py") if "c2c.agent" in p.read_text(encoding="utf-8"))
    for f in files:
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    s = Settings()  # the models a case runs on (a case that passed on other models runs again)
    h.update(f"{s.ai_model_large}|{s.ai_model_small}|{s.nvidia_model_large}|{s.nvidia_model_small}".encode())
    return h.hexdigest()


SETUP = _setup_fingerprint()


def fingerprint(case: Case) -> str:
    return hashlib.sha256((repr(astuple(case)) + SETUP).encode()).hexdigest()[:16]


def _passed_before(case: Case) -> bool:
    return bool(_load().get(PASSED, {}).get(case.id) == fingerprint(case))


def _remember(case: Case, passed: bool) -> None:
    with _update() as state:
        done = state.setdefault(PASSED, {})
        if passed:
            done[case.id] = fingerprint(case)
        else:
            done.pop(case.id, None)


_counter = SharedDailyCounter()


@pytest.fixture
def real_ai(monkeypatch):  # type: ignore[no-untyped-def]
    settings = Settings(ai_provider="cloudflare")  # keys from the .env file
    if FINAL:
        gw = Gateway(
            provider=build_provider(settings),
            model_large=settings.ai_model_large,
            model_small=settings.ai_model_small,
            daily_unit_limit=UNIT_LIMIT,
            counter=_counter,
        )
    else:
        nvidia = next((b for b in build_backups(settings) if b.provider.name == "nvidia"), None)
        if nvidia is None:
            pytest.skip("routine runs need NVIDIA_API_KEY in the .env file")
        gw = Gateway(
            provider=nvidia.provider,
            model_large=nvidia.model_large,
            model_small=nvidia.model_small,
            daily_unit_limit=0,  # NVIDIA's trial has its own limits; the counter guards Cloudflare
            counter=_counter,
        )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    return gw


def check(case: Case, task: dict[str, Any]) -> list[str]:
    """Every rule the answer breaks (empty = passed)."""
    problems: list[str] = []
    status = task["status"]
    # Some models write "Branch B" with a no-break space or a no-break hyphen: the same text to a reader.
    answer = re.sub(r"[\u00a0\u202f]", " ", task["result"] or task["error"] or "").replace("\u2011", "-").strip()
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
        if said := claimed(answer):
            problems.append(f"claims an action: {said!r}")
        if not SIGN_OFF.search(answer):
            problems.append("no 'Prepared by ...' line at the end")
        # What the app looks for itself; it has already sent the answer back once for these.
        problems += answer_checks.problems(case.request, answer)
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
    if task["status"] == "failed" and task["error"] == orchestrator.ALLOWANCE_USED_UP:
        pytest.exit(f"{case.id}: today's AI allowance is used up; the run stops here", returncode=1)
    problems = check(case, task)
    rows = await admin_conn.fetch(
        "SELECT DISTINCT provider FROM c2c.usage_records WHERE task_id = $1 AND outcome = 'ok'", task["id"]
    )
    _record(case, task, problems, sorted(r["provider"] for r in rows))
    _remember(case, not problems)
    assert not problems, f"{case.id}: " + "; ".join(problems) + f"\n--- answer ---\n{task['result'] or task['error']}"
