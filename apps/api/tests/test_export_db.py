"""Downloads of an AI answer (E6-6) against a real PostgreSQL: the creator can download a finished
answer as PDF, Word or Excel; the files open and hold the answer, its tables (Excel as numbers)
and the AI notice; a formula-looking cell stays text; colleagues, other companies and unfinished
answers are refused; downloads are audited. Synthetic data."""

import io
import uuid
from collections.abc import Sequence
from typing import Any

import pytest
from docx import Document as Docx
from openpyxl import load_workbook

from c2c_api.ai import orchestrator
from c2c_api.ai.gateway import Gateway, MemoryUsageCounter
from c2c_api.ai.providers import FakeProvider, Message
from c2c_api.modules.tasks import export
from tests.conftest import TestUser
from tests.test_business_db import _join, _org
from tests.test_tasks_db import _act, _create, _phase, _plan

pytestmark = pytest.mark.db

ANSWER = """## Summary
The margin is **38.3%** (MARK-EXPORT).

| Item | Monthly |
|---|---|
| Revenue | 60,000 |
| Net change | (2,000) |
| Margin | 38.3% |
| Note | =HYPERLINK("http://example.invalid") |

- First point
- Second point

Prepared by Finance AI"""


def _fake(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            return _act("final", answer="## Summary\nWorked out.")
        return ANSWER

    gw = Gateway(
        provider=FakeProvider(responder=responder),
        model_large="big",
        model_small="small",
        daily_unit_limit=0,
        counter=MemoryUsageCounter(),
    )
    monkeypatch.setattr(orchestrator, "get_gateway", lambda: gw)
    monkeypatch.setattr(orchestrator, "RETRY_DELAYS", [0.0, 0.0])


async def test_download_a_finished_answer(client, monkeypatch, admin_conn) -> None:  # type: ignore[no-untyped-def]
    _fake(monkeypatch)
    owner, colleague, stranger = TestUser("exp-owner"), TestUser("exp-colleague"), TestUser("exp-stranger")
    org = await _org(client, owner, "Export Co")
    await _join(client, owner, org, colleague, "standard_employee")
    other_org = await _org(client, stranger, "Other Export Co")
    task_id = (await _create(client, owner, org, "What is our margin this quarter?"))["id"]
    url = f"/v1/orgs/{org}/tasks/{task_id}/export"

    pdf = await client.get(f"{url}?format=pdf", headers=owner.headers)
    assert pdf.status_code == 200, pdf.text
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert 'attachment; filename="c2c-what-is-our-margin-this-quarter-' in pdf.headers["content-disposition"]
    assert pdf.headers["cache-control"] == "no-store"

    docx = await client.get(f"{url}?format=docx", headers=owner.headers)
    assert docx.status_code == 200
    text = "\n".join(p.text for p in Docx(io.BytesIO(docx.content)).paragraphs)
    assert "MARK-EXPORT" in text and export.DISCLAIMER in text
    tables = Docx(io.BytesIO(docx.content)).tables
    assert tables[0].rows[1].cells[1].text == "60,000"

    xlsx = await client.get(f"{url}?format=xlsx", headers=owner.headers)
    assert xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx.content))
    assert wb.sheetnames == ["Answer", "Table 1"]
    sheet = wb["Table 1"]
    assert [c.value for c in sheet["B"]] == ["Monthly", 60000, -2000, 0.383, '=HYPERLINK("http://example.invalid")']
    assert sheet["B5"].data_type == "s"  # stays text, never a formula
    assert any("MARK-EXPORT" in str(c.value) for c in wb["Answer"]["A"])

    # Refused: a colleague (cannot see it), another company, an unknown format or request.
    assert (await client.get(f"{url}?format=pdf", headers=colleague.headers)).status_code == 404
    other = f"/v1/orgs/{other_org}/tasks/{task_id}/export?format=pdf"
    assert (await client.get(other, headers=stranger.headers)).status_code == 404
    assert (await client.get(f"{url}?format=csv", headers=owner.headers)).status_code == 422
    missing = f"/v1/orgs/{org}/tasks/{uuid.uuid4()}/export?format=pdf"
    assert (await client.get(missing, headers=owner.headers)).status_code == 404

    # Refused: an answer that is not finished.
    await admin_conn.execute("UPDATE c2c.tasks SET status = 'failed' WHERE id = $1", uuid.UUID(task_id))
    assert (await client.get(f"{url}?format=pdf", headers=owner.headers)).status_code == 409

    formats = await admin_conn.fetch(
        "SELECT metadata->>'format' AS f FROM c2c.audit_logs WHERE action = 'task.export' AND target_id = $1"
        " ORDER BY created_at",
        task_id,
    )
    assert [r["f"] for r in formats] == ["pdf", "docx", "xlsx"]


def test_figures_become_numbers_and_words_stay_text() -> None:
    assert export.number("60,000") == (60000, False)
    assert export.number("(2,000)") == (-2000, False)
    assert export.number("-6,000") == (-6000, False)
    assert export.number("41.7%") == (pytest.approx(0.417), True)
    assert export.number("PKR 50,000") == (50000, False)
    assert export.number("Revenue") is None
    assert export.number("2026-12-19") is None
    assert export.number("=1+1") is None
    assert (
        export.filename("Plan: Q3 / budget?!", export.datetime(2026, 12, 19), "xlsx")
        == "c2c-plan-q3-budget-2026-12-19.xlsx"
    )
    assert export.filename("???", export.datetime(2026, 12, 19), "pdf") == "c2c-answer-2026-12-19.pdf"
