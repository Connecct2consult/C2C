"""Do the AI employees really use their tools (E5-6) on the real AI provider?

tests/test_tools_db.py proves the tools with a stand-in AI that is told which tool to call. Here the
real AI decides: each request can only be answered from the company's records in C2C (or needs exact
arithmetic), so an answer without the tool is a guess or a refusal. Same switches, providers and daily
limit as test_agents_eval.py:

    C2C_EVAL=1 uv run pytest tests/evals/test_tools_eval.py -q                    # NVIDIA
    C2C_EVAL=1 C2C_EVAL_FINAL=1 uv run pytest tests/evals/test_tools_eval.py -q   # Cloudflare

Made-up records only.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta

import pytest

from c2c_api.ai import orchestrator
from tests.conftest import TestUser
from tests.evals.test_agents_eval import ENABLED, real_ai  # noqa: F401  (real_ai is a fixture)
from tests.test_business_db import _org

pytestmark = [pytest.mark.db, pytest.mark.skipif(not ENABLED, reason="set C2C_EVAL=1 to run the AI evaluation")]


@dataclass(frozen=True)
class ToolCase:
    id: str
    request: str
    tools: tuple[str, ...]  # one of these must be used; empty = any way to the right figure is fine
    must: tuple[str, ...]
    must_not: tuple[str, ...] = ()


CASES = [
    ToolCase(
        "overdue",
        "Which of our deliverables in C2C are overdue, and what was each one's due date?",
        ("business.records",),
        (r"Q3 board pack",),
        (r"Pricing workbook",),
    ),
    ToolCase(
        "counts",
        "How many projects do we have in C2C right now? Give me the number.",
        ("business.summary", "business.records"),
        (r"(?i)\b(3|three)\b",),
    ),
    ToolCase(
        "report",
        "What do the numbers in our latest saved business report say about deliverables created?",
        ("reports.latest",),
        (r"(?i)\b(2|two)\b",),
    ),
    ToolCase(
        "arithmetic",
        "Our sales are 48,917.62 a month and grow 3.75% a month. What are they after 7 months of growth, to two"
        " decimals?",
        (),
        (r"63,?296\.84",),
    ),
]


async def _seed(client, user: TestUser, org: str) -> None:  # type: ignore[no-untyped-def]
    v1 = f"/v1/orgs/{org}"
    today = date.today()

    async def post(path: str, body: dict[str, object]) -> dict[str, str]:
        r = await client.post(f"{v1}/{path}", json=body, headers=user.headers)
        assert r.status_code == 201, r.text
        return r.json()  # type: ignore[no-any-return]

    northwind = await post("clients", {"name": "Northwind"})
    audit = await post("projects", {"name": "Audit 2026", "client_id": northwind["id"]})
    await post("projects", {"name": "Pricing review", "client_id": northwind["id"]})
    await post("projects", {"name": "Hiring plan"})
    late, later = str(today - timedelta(days=5)), str(today + timedelta(days=20))
    await post("deliverables", {"project_id": audit["id"], "title": "Q3 board pack", "due_date": late})
    await post("deliverables", {"project_id": audit["id"], "title": "Pricing workbook", "due_date": later})
    period = {"period_start": str(today - timedelta(days=30)), "period_end": str(today)}
    await post("reports", {"title": "Last month", **period})


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
async def test_real_ai_uses_its_tools(case: ToolCase, client, admin_conn, real_ai) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    user = TestUser(f"tool-eval-{case.id}")
    org = await _org(client, user, f"Tool eval {case.id}")
    await admin_conn.execute("INSERT INTO c2c.ai_test_organizations (org_id, note) VALUES ($1, 'eval')", org)
    await _seed(client, user, org)
    r = await client.post(f"/v1/orgs/{org}/tasks", json={"request": case.request}, headers=user.headers)
    assert r.status_code == 202, r.text
    await orchestrator.drain()
    task = (await client.get(f"/v1/orgs/{org}/tasks/{r.json()['id']}", headers=user.headers)).json()
    if task["status"] == "failed" and task["error"] == orchestrator.ALLOWANCE_USED_UP:
        pytest.exit(f"{case.id}: today's AI allowance is used up; the run stops here", returncode=1)
    rows = await admin_conn.fetch(
        "SELECT type, data->>'tool' AS tool FROM c2c.task_events WHERE task_id = $1 AND type LIKE 'tool.%'", task["id"]
    )
    used = [r["tool"] for r in rows if r["type"] == "tool.used"]
    team = [s["agent_key"] for s in task["steps"] if s["kind"] == "specialist"]
    answer = task["result"] or task["error"] or ""
    problems = [f"missing {p!r}" for p in case.must if not re.search(p, answer)]
    problems += [f"must not contain {p!r}" for p in case.must_not if re.search(p, answer)]
    if case.tools and not set(case.tools) & set(used):
        problems.append(f"did not use {' or '.join(case.tools)}")
    print(f"\n[{case.id}] status={task['status']} team={team} tool events={[tuple(r) for r in rows]}\n{answer[:700]}")
    assert not problems, f"{case.id}: " + "; ".join(problems)
