"""Tool library v1 (E5-6) against a real PostgreSQL: FP&A AI reads the company's overdue
deliverables and newest saved report through business.records and reports.latest; it sees only
its own company's records, never contact details or descriptions; bad inputs are refused with a
message the AI can act on; migration 0021 gave the tools to Finance, FP&A and Business Analyst AI
as a new, active version. Synthetic data."""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

import pytest

from c2c_api.ai import tools
from c2c_api.ai.providers import Message
from tests.conftest import TestUser
from tests.test_business_db import _org
from tests.test_tasks_db import _act, _create, _get, _phase, _plan, _use

pytestmark = pytest.mark.db


async def test_records_and_latest_report(client, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    actions = iter(
        [
            _act("tool", "business.records", "deliverables overdue"),
            _act("tool", "reports.latest"),
            _act("tool", "business.records", "projects"),
            _act("final", answer="## Summary\nOne deliverable is overdue."),
        ]
    )

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return _plan("fpa")
        if phase == "act":
            return next(actions)
        return "One deliverable is overdue.\n\nPrepared by FP&A AI"

    fake = _use(monkeypatch, responder)
    owner, other = TestUser("tools-owner"), TestUser("tools-other")
    org = await _org(client, owner, "Tools Co")
    other_org = await _org(client, other, "Other Tools Co")
    v1 = f"/v1/orgs/{org}"
    late = str(date.today() - timedelta(days=5))
    cl = (
        await client.post(
            f"{v1}/clients", json={"name": "Northwind", "email": "ceo@northwind.example"}, headers=owner.headers
        )
    ).json()
    pr = (
        await client.post(
            f"{v1}/projects",
            json={"name": "Audit 2026", "client_id": cl["id"], "description": "PRIVATE-DESC", "due_date": late},
            headers=owner.headers,
        )
    ).json()
    r = await client.post(
        f"{v1}/deliverables",
        json={"project_id": pr["id"], "title": "Q3 board pack", "due_date": late},
        headers=owner.headers,
    )
    assert r.status_code == 201, r.text
    start = date.today() - timedelta(days=30)
    r = await client.post(
        f"{v1}/reports",
        json={"title": "Last month", "period_start": str(start), "period_end": str(date.today())},
        headers=owner.headers,
    )
    assert r.status_code == 201, r.text
    op = await client.post(f"/v1/orgs/{other_org}/projects", json={"name": "OTHER-CO-PROJECT"}, headers=other.headers)
    assert op.status_code == 201

    task = await _get(client, owner, org, (await _create(client, owner, org))["id"])
    assert task["status"] == "completed", task
    seen = [
        c["messages"][-1].content for c in fake.calls if c["json_schema"] and "action" in c["json_schema"]["properties"]
    ]

    # The Executive AI is told who can look up what, so it assigns the work instead of asking the person.
    plan = next(c["messages"][-1].content for c in fake.calls if _phase(c["json_schema"]) == "plan")
    lines = {line.split(":")[0]: line for line in plan.splitlines() if line.startswith("- ")}
    assert "Can look up in C2C: " in lines["- fpa"] and "newest saved business report" in lines["- fpa"]
    assert "Can look up in C2C: what the company's own files say" in lines["- marketing"]  # its only tool (0038)

    overdue = seen[1]
    assert '"total": 1' in overdue and "Q3 board pack" in overdue and late in overdue
    report = seen[2]
    assert '"title": "Last month"' in report and '"deliverables_created": 1' in report
    assert "Q3 board pack" not in report  # numbers only, not the lists behind them
    projects = seen[3]
    assert "Audit 2026" in projects
    assert "OTHER-CO-PROJECT" not in projects  # another company's records never appear
    everything = "\n".join(seen)
    assert "ceo@northwind.example" not in everything and "PRIVATE-DESC" not in everything
    types = [e["type"] for e in task["events"]]
    assert types.count("tool.used") == 3

    # Migration 0021: a version with the tools, the earlier version kept; later versions keep the tools.
    rows = await admin_conn.fetch(
        "SELECT a.key, a.allowed_tools, v.version FROM c2c.agents a"
        " JOIN c2c.agent_versions v ON v.agent_key = a.key AND v.note LIKE 'Tool library v1%'"
        " WHERE a.key IN ('finance', 'fpa', 'business_analyst') ORDER BY a.key"
    )
    assert [r["key"] for r in rows] == ["business_analyst", "finance", "fpa"]
    for row in rows:
        assert {"business.records", "reports.latest", "business.summary"} <= set(row["allowed_tools"]), row["key"]
        older = await admin_conn.fetchval(
            "SELECT count(*) FROM c2c.agent_versions WHERE agent_key = $1 AND version < $2",
            row["key"],
            row["version"],
        )
        assert older >= 1
    marketing = await admin_conn.fetchval("SELECT allowed_tools FROM c2c.agents WHERE key = 'marketing'")
    assert "business.records" not in marketing


async def test_calculator_keeps_enough_decimals_and_reads_common_signs() -> None:
    ctx = tools.ToolContext(session=None, org_id=None)  # type: ignore[arg-type]  # calc reads nothing
    calc = tools.TOOLS["calc.evaluate"].run
    assert await calc(ctx, "(1 + 0.0375) ** 7") == "1.29394774"  # not 1.2939, which made 63,294.51
    assert (await calc(ctx, "48,917.62 * (1 + 3.75 / 100)^7")).startswith("63296.844")
    assert await calc(ctx, "6 \u00d7 3 \u00f7 2 \u2212 1") == "8"
    assert await calc(ctx, "999999999999999999 + 0") == "999999999999999999"
    with pytest.raises(tools.ToolInputError, match="powers are limited"):
        await calc(ctx, "9^999")
    # Several calculations in one call: one line each, and an error says which one is wrong.
    assert await calc(ctx, "92,000 - 63,500; 28500 - 40000;\n-11500 / 40000 * 100") == (
        "92,000 - 63,500 = 28500\n28500 - 40000 = -11500\n-11500 / 40000 * 100 = -28.75"
    )
    with pytest.raises(tools.ToolInputError, match="1 / 0: division by zero"):
        await calc(ctx, "2 + 2; 1 / 0")
    # Named steps, as the AI writes them; a name works only after it was given, and nothing else runs.
    assert await calc(ctx, "price = 50 * (1 - 10 / 100); units = 1,150; price * units") == (
        "price = 45\nunits = 1150\nprice * units = 51750"
    )
    with pytest.raises(tools.ToolInputError, match="'price' has no value yet"):
        await calc(ctx, "price * 2")
    for bad in ("__import__('os')", "a = (1).real", "a = 1; a.real", "a == 1", "[1][0]", "'x' * 9"):
        with pytest.raises(tools.ToolInputError):
            await calc(ctx, bad)
    with pytest.raises(tools.ToolInputError, match="at most 12"):
        await calc(ctx, "1 + 1;" * 13)
    with pytest.raises(tools.ToolInputError, match="give an arithmetic expression"):
        await calc(ctx, " ; ")


async def test_records_input_is_checked() -> None:
    ctx = tools.ToolContext(session=None, org_id=None)  # type: ignore[arg-type]  # refused before any read
    with pytest.raises(tools.ToolInputError, match="say which records"):
        await tools.TOOLS["business.records"].run(ctx, "invoices")
    with pytest.raises(tools.ToolInputError, match="only projects and deliverables have due dates"):
        await tools.TOOLS["business.records"].run(ctx, "clients overdue")
