"""A company's financial records (migration 0042) against a real PostgreSQL. Made-up data only.

* Adding, changing, listing and deleting income and expenses. Amounts are exact, totals are
  worked out by the database, one line per currency, and never added across currencies. Links go
  only to the same company's clients and projects (the database refuses others too). Every change
  is audited with the record id only.
* Who may see them: only people with ``finance.records.read``. Not other employees, not another
  company, not C2C staff (not even during support access), and the same directly in SQL.
* Part 18 critical test 2: the AI reads them (``finance.read_records``) for a finance manager
  and refuses for an employee without the permission (``tool.denied``). The figures do not reach
  that employee any other way: not through the manager's answer, a follow-up of it, its export,
  search, notifications or a saved report.
"""

from collections.abc import Sequence
from datetime import date
from typing import Any

import pytest

from c2c_api.ai import orchestrator, tools
from c2c_api.ai.providers import Message
from tests.conftest import TestUser
from tests.test_business_db import _join, _org
from tests.test_support_db import _staff
from tests.test_tasks_db import _act, _get, _phase, _plan, _use

pytestmark = pytest.mark.db

SECRET = "ZEBRA-RENT-LINE"  # a word that appears only in one record's description


def _rec(**over: Any) -> dict[str, Any]:
    body = {"entry_date": "2026-03-05", "kind": "income", "category": "Consulting", "amount": "1000.10"}
    return {**body, "currency": "USD", **over}


async def _add(client, user: TestUser, org: str, **over: Any) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    r = await client.post(f"/v1/orgs/{org}/finance/records", json=_rec(**over), headers=user.headers)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def _books(client, owner: TestUser, org: str) -> None:  # type: ignore[no-untyped-def]
    """Made-up income and expenses in two currencies over two months."""
    await _add(client, owner, org)
    await _add(client, owner, org, entry_date="2026-03-20", amount="0.10")
    await _add(client, owner, org, entry_date="2026-03-21", amount="0.20")
    await _add(client, owner, org, kind="expense", category="Rent", amount="400.00", description=f"Office {SECRET}")
    await _add(client, owner, org, entry_date="2026-04-02", kind="expense", category="Rent", amount="400.00")
    await _add(client, owner, org, entry_date="2026-04-03", amount="900.00", currency="EUR")


async def test_records_totals_links_and_audit(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner, other = TestUser("fin-owner"), TestUser("fin-other")
    org, other_org = await _org(client, owner, "Books Co"), await _org(client, other, "Other Books Co")
    v1 = f"/v1/orgs/{org}/finance"
    await _books(client, owner, org)

    # The database adds them up exactly (0.10 + 0.20 is 0.30, never 0.30000000000000004), per currency.
    r = await client.get(f"{v1}/summary", params={"start": "2026-01-01", "end": "2026-12-31"}, headers=owner.headers)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["totals"] == [
        {"month": "2026-01-01", "currency": "EUR", "income": "900.00", "expense": "0.00", "net": "900.00", "count": 1},
        {"month": "2026-01-01", "currency": "USD", "income": "1000.40", "expense": "800.00", "net": "200.40",
         "count": 5},
    ]  # fmt: skip
    months = {(m["month"], m["currency"]): (m["income"], m["expense"]) for m in s["months"]}
    assert months == {
        ("2026-03-01", "USD"): ("1000.40", "400.00"),
        ("2026-04-01", "USD"): ("0.00", "400.00"),
        ("2026-04-01", "EUR"): ("900.00", "0.00"),
    }
    cats = {(c["kind"], c["category"], c["currency"]): c["total"] for c in s["categories"]}
    assert cats[("expense", "Rent", "USD")] == "800.00" and cats[("income", "Consulting", "EUR")] == "900.00"
    # Only an end: the 12 calendar months up to it. A date out of range is refused, never a crash.
    only_end = (await client.get(f"{v1}/summary", params={"end": "2024-12-31"}, headers=owner.headers)).json()
    assert (only_end["start"], only_end["end"]) == ("2024-01-01", "2024-12-31")
    for bad in ({"end": "0001-01-01"}, {"start": "1999-12-31"}, {"start": "2026-05-01", "end": "2026-04-01"}):
        r = await client.get(f"{v1}/summary", params=bad, headers=owner.headers)
        assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_dates", (bad, r.text)

    # Lists: newest first, filters, and words in the description.
    page = (await client.get(f"{v1}/records", headers=owner.headers)).json()
    assert page["total"] == 6 and page["items"][0]["entry_date"] == "2026-04-03"
    assert (await client.get(f"{v1}/records", params={"currency": "eur"}, headers=owner.headers)).json()["total"] == 1
    found = (await client.get(f"{v1}/records", params={"q": SECRET.lower()}, headers=owner.headers)).json()
    assert found["total"] == 1 and found["items"][0]["category"] == "Rent"
    assert (await client.get(f"{v1}/records", params={"kind": "expense"}, headers=owner.headers)).json()["total"] == 2

    # Bad input is refused before the database.
    for bad in (
        {"amount": "0"}, {"amount": "-5"}, {"amount": "1.005"}, {"amount": "1e20"}, {"currency": "US"},
        {"currency": "U$D"}, {"entry_date": "1999-12-31"}, {"entry_date": "2999-01-01"}, {"kind": "transfer"},
        {"category": ""}, {"description": "x" * 1001}, {"org_id": other_org},
    ):  # fmt: skip
        r = await client.post(f"{v1}/records", json=_rec(**bad), headers=owner.headers)
        assert r.status_code == 422, (bad, r.text)
    assert (await _add(client, owner, org, currency="gbp"))["currency"] == "GBP"
    assert (await _add(client, owner, org, category="Office\n\t rent"))["category"] == "Office rent"

    # Links: only this company's client or project.
    mine = (await client.post(f"/v1/orgs/{org}/clients", json={"name": "Northwind"}, headers=owner.headers)).json()
    theirs = (
        await client.post(f"/v1/orgs/{other_org}/clients", json={"name": "Elsewhere"}, headers=other.headers)
    ).json()
    r = await client.post(f"{v1}/records", json=_rec(client_id=theirs["id"]), headers=owner.headers)
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_client_id"
    linked = await _add(client, owner, org, client_id=mine["id"])
    assert linked["client_name"] == "Northwind"
    # The database itself refuses another company's client (composite foreign key).
    with pytest.raises(Exception, match="foreign key"):
        await admin_conn.execute(
            "UPDATE c2c.financial_records SET client_id = $1::uuid WHERE id = $2::uuid", theirs["id"], linked["id"]
        )

    # Change and delete; deleting the client keeps the record and empties the link.
    r = await client.patch(
        f"{v1}/records/{linked['id']}", json={"amount": "12.50", "category": "  Fees "}, headers=owner.headers
    )
    assert r.status_code == 200 and r.json()["amount"] == "12.50" and r.json()["category"] == "Fees"
    r = await client.patch(f"{v1}/records/{linked['id']}", json={"amount": None}, headers=owner.headers)
    assert r.status_code == 400
    assert (await client.delete(f"/v1/orgs/{org}/clients/{mine['id']}", headers=owner.headers)).status_code == 204
    kept = (await client.get(f"{v1}/records/{linked['id']}", headers=owner.headers)).json()
    assert kept["client_id"] is None and kept["amount"] == "12.50"
    assert (await client.delete(f"{v1}/records/{linked['id']}", headers=owner.headers)).status_code == 204
    assert (await client.get(f"{v1}/records/{linked['id']}", headers=owner.headers)).status_code == 404

    # Another company never reaches them, also with the record's id.
    assert (await client.get(f"/v1/orgs/{other_org}/finance/records", headers=other.headers)).json()["total"] == 0
    some = page["items"][0]["id"]
    assert (await client.get(f"/v1/orgs/{other_org}/finance/records/{some}", headers=other.headers)).status_code == 404
    assert (await client.get(f"{v1}/records/{some}", headers=other.headers)).status_code in (403, 404)

    # Every change is audited with the record's id only: no amounts, categories or descriptions.
    rows = await admin_conn.fetch(
        "SELECT action, target_id AS target, metadata::text AS meta FROM c2c.audit_logs"
        " WHERE org_id = $1::uuid AND action LIKE 'finance.record.%' ORDER BY id",
        org,
    )
    actions = [r["action"] for r in rows]
    assert actions.count("finance.record.created") == 9
    assert actions[-2:] == ["finance.record.updated", "finance.record.deleted"]  # the refused change is not
    assert {r["target"] for r in rows[-2:]} == {linked["id"]}
    meta = " ".join(str(r["meta"]) for r in rows)
    assert "12.50" not in meta and SECRET not in meta and "Fees" not in meta


async def test_only_people_with_the_permission_see_them(client, app_conn, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("fin2-owner")
    roles = ("finance_manager", "org_admin", "department_manager", "standard_employee", "read_only_viewer")
    people = {role: TestUser(f"fin2-{role[:8]}") for role in roles}
    org = await _org(client, owner, "Who Sees Co")
    for role, person in people.items():
        await _join(client, owner, org, person, role)
    record = await _add(client, owner, org, description=SECRET)
    v1 = f"/v1/orgs/{org}/finance"
    for role, person in people.items():
        h = person.headers
        ok = role in ("finance_manager", "org_admin")
        assert (await client.get(f"{v1}/records", headers=h)).status_code == (200 if ok else 403), role
        assert (await client.get(f"{v1}/summary", headers=h)).status_code == (200 if ok else 403), role
        assert (await client.get(f"{v1}/records/{record['id']}", headers=h)).status_code == (200 if ok else 403)
        assert (await client.post(f"{v1}/records", json=_rec(), headers=h)).status_code == (201 if ok else 403)

    # Directly in SQL, under Row Level Security, as each person in the company.
    async def visible(user: TestUser, in_org: str = org) -> int:
        async with app_conn.transaction():
            await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(user.id))
            await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", in_org)
            return int(await app_conn.fetchval("SELECT count(*) FROM c2c.financial_records"))

    assert await visible(owner) == 3
    assert await visible(people["finance_manager"]) == 3
    assert await visible(people["standard_employee"]) == 0
    assert await visible(people["read_only_viewer"]) == 0

    # Another company's owner, with records of their own: none of this company's, through the API or in
    # SQL, whether their own company or this one is set as current.
    stranger = TestUser("fin2-stranger")
    their_org = await _org(client, stranger, "Elsewhere Co")
    await _add(client, stranger, their_org)
    sh = stranger.headers
    assert (await client.get(f"{v1}/records", headers=sh)).status_code in (403, 404)
    assert (await client.get(f"{v1}/summary", headers=sh)).status_code in (403, 404)
    assert (await client.get(f"{v1}/records/{record['id']}", headers=sh)).status_code in (403, 404)
    own = (await client.get(f"/v1/orgs/{their_org}/finance/records", headers=sh)).json()
    assert own["total"] == 1 and record["id"] not in {r["id"] for r in own["items"]}
    found = await client.get(f"/v1/orgs/{their_org}/finance/records/{record['id']}", headers=sh)
    assert found.status_code == 404
    assert await visible(stranger, their_org) == 1  # only their own
    assert await visible(stranger, org) == 0  # not a member here: nothing, even naming this company

    employee = str(people["standard_employee"].id)
    with pytest.raises(Exception, match="row-level security"):  # nor can an employee add one in SQL
        async with app_conn.transaction():
            await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", employee)
            await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", org)
            await app_conn.execute(
                "INSERT INTO c2c.financial_records (org_id, entry_date, kind, category, amount, currency, created_by)"
                " VALUES ($1::uuid, '2026-01-01', 'income', 'X', 1, 'USD', $2::uuid)",
                org,
                employee,
            )

    # C2C staff, even the platform owner during time-limited support access, never see them.
    r = await client.post(
        f"/v1/orgs/{org}/support/grants", json={"reason": "Help with our records", "hours": 1}, headers=owner.headers
    )
    assert r.status_code == 201, r.text
    staff = await _staff(client, monkeypatch, database, "fin2-staff", "platform_owner")
    view = await client.get(f"/v1/platform/support/orgs/{org}", headers=staff.mfa_headers)
    assert view.status_code == 200, view.text
    assert SECRET not in view.text and "1000.10" not in view.text
    assert await visible(staff) == 0


async def test_ai_reads_them_only_for_people_who_may_see_them(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Part 18 critical test 2: an unauthorised employee cannot reach restricted financial information."""
    queue: list[str] = []

    def responder(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
        phase = _phase(schema)
        if phase == "plan":
            return _plan("finance")
        if phase == "act":
            return queue.pop(0)
        return "Rent was 800.00 USD.\n\nPrepared by Finance AI"

    fake = _use(monkeypatch, responder)
    owner, manager, employee = TestUser("fin3-owner"), TestUser("fin3-manager"), TestUser("fin3-employee")
    org = await _org(client, owner, "AI Books Co")
    await _join(client, owner, org, manager, "finance_manager")
    await _join(client, owner, org, employee, "standard_employee")
    await _books(client, owner, org)

    async def ask(person: TestUser, **extra: Any) -> tuple[int, dict[str, Any], list[str], str]:
        queue[:] = [
            _act("tool", "finance.read_records", "expenses 2026"),
            _act("final", answer="## Summary\nRent was 800.00 USD."),
        ]
        start = len(fake.calls)
        r = await client.post(
            f"/v1/orgs/{org}/tasks", json={"request": "What did we spend on rent this year?", **extra},
            headers=person.headers,
        )  # fmt: skip
        if r.status_code != 202:
            return r.status_code, {}, [], ""
        await orchestrator.drain()
        task = await _get(client, person, org, r.json()["id"])
        calls = fake.calls[start:]
        acts = [c["messages"][-1].content for c in calls if _phase(c["json_schema"]) == "act"]
        plan = next(c["messages"][-1].content for c in calls if _phase(c["json_schema"]) == "plan")
        return 202, task, acts, plan

    def finance_line(plan: str) -> str:
        return next(x for x in plan.splitlines() if x.startswith("- finance"))

    # The finance manager: exact totals from the database, per currency.
    _, task, acts, plan = await ask(manager)
    assert task["status"] == "completed", task
    out = acts[1]
    assert '"expense": "800.00"' in out and '"currency": "USD"' in out and SECRET in out
    assert "never add amounts in different currencies together" in out
    assert "the company's own income and expenses" in finance_line(plan)
    assert "tool.used" in [e["type"] for e in task["events"]]

    # The employee: refused, recorded, and the Executive AI is not told the records can be looked up.
    _, mine, acts, plan = await ask(employee)
    assert mine["status"] == "completed", mine
    assert "tool.denied" in [e["type"] for e in mine["events"]]
    assert "may not see this information" in acts[1]
    assert "income and expenses" not in finance_line(plan)
    told = "\n".join(m.content for c in fake.calls[-3:] for m in c["messages"])
    assert SECRET not in told and "1000.40" not in told and '"expense": "800.00"' not in told

    # Nor another way: the manager's answer, a follow-up of it, its export, search, notifications.
    h = employee.headers
    assert (await client.get(f"/v1/orgs/{org}/tasks/{task['id']}", headers=h)).status_code == 404
    assert task["id"] not in [t["id"] for t in (await client.get(f"/v1/orgs/{org}/tasks", headers=h)).json()]
    status, *_ = await ask(employee, follows_task_id=task["id"])
    assert status == 404
    r = await client.get(f"/v1/orgs/{org}/tasks/{task['id']}/export", params={"format": "pdf"}, headers=h)
    assert r.status_code == 404
    r = await client.get("/v1/search", params={"q": SECRET}, headers=h)
    assert r.status_code == 200 and r.text.count(SECRET) == 1  # only the question, echoed back
    r = await client.get("/v1/me/notifications", headers=h)
    assert r.status_code == 200 and SECRET not in r.text and "800.00" not in r.text
    # A saved business report counts records; it never holds financial records.
    r = await client.post(
        f"/v1/orgs/{org}/reports",
        json={"title": "Year", "period_start": "2026-01-01", "period_end": "2026-12-01"},
        headers=owner.headers,
    )
    assert r.status_code == 201, r.text
    assert SECRET not in r.text and "800.00" not in r.text and "1000.40" not in r.text


async def test_tool_input() -> None:
    today = date(2026, 12, 26)
    period = tools._finance_period
    assert period("", today) == (date(2026, 1, 1), today)  # the last 12 months, this one included
    assert period("last 3 months", today) == (date(2026, 10, 1), today)
    assert period("2026-01 to 2026-06", today) == (date(2026, 1, 1), date(2026, 6, 30))
    assert period("expenses 2026-02", today) == (date(2026, 2, 1), date(2026, 2, 28))
    assert period("2025-12-01 to 2026-01-15", today) == (date(2025, 12, 1), date(2026, 1, 15))
    assert period("income 2025", today) == (date(2025, 1, 1), date(2025, 12, 31))
    assert period("2025 to 2026", today) == (date(2025, 1, 1), date(2026, 12, 31))
    assert period("2026-01 through 2026-06", today) == (date(2026, 1, 1), date(2026, 6, 30))
    assert period("expenses in march 2026", today) == (date(2026, 3, 1), date(2026, 3, 31))
    assert period("last month", today) == (date(2026, 11, 1), date(2026, 11, 30))
    assert period("this year", today) == (date(2026, 1, 1), today)
    assert period("last 2 years", today) == (date(2025, 1, 1), today)
    for words in ("january 2026 to march 2026", "jan-mar 2026", "between 2026-01 and 2026-03", "2026-01 until 2026-03"):
        assert period(words, today) == (date(2026, 1, 1), date(2026, 3, 31)), words
    assert period("nov 2025 to feb 2026", today) == (date(2025, 11, 1), date(2026, 2, 28))
    assert period("expenses may 2026", today) == (date(2026, 5, 1), date(2026, 5, 31))
    assert period("previous month", today) == (date(2026, 11, 1), date(2026, 11, 30))
    assert period("income year to date", today) == (date(2026, 1, 1), today)
    # Never part of what was asked, or more than it, without a word: refused, so the AI asks again.
    for unclear in (
        "since march 2026", "before 2026-03", "first week of march 2026", "first half of 2026", "h1 2026",
        "2026-01, 2026-02 and 2026-03", "2026-03 vs 2026-04", "2026 vs 2025", "this year vs last year",
        "2026-01 to march 2026", "expenses in march", "last six months", "all time", "2026-01 2026-06",
        "january 2026 to march 2026 and may 2026", "2026-01 to 2026-03 vs 2025-01 to 2025-03",
    ):  # fmt: skip
        with pytest.raises(tools.ToolInputError):
            print(unclear, period(unclear, today))
    for bad, why in (
        ("2026-13", "YYYY-MM"),
        ("2026-06 to 2026-01", "before its start"),
        ("2020-01 to 2026-01", "36"),
        ("q1 2026", "first quarter"),  # refused, never read as the whole year
        ("since june", "first quarter"),
        ("last 40 months", "36"),
    ):
        with pytest.raises(tools.ToolInputError, match=why):
            period(bad, today)
    assert tools.TOOLS["finance.read_records"].permission == "finance.records.read"


async def test_migration_gives_the_tool_to_finance_and_fpa_only(admin_conn) -> None:  # type: ignore[no-untyped-def]
    rows = {
        r["key"]: r["allowed_tools"]
        for r in await admin_conn.fetch("SELECT key, allowed_tools FROM c2c.agents WHERE active")
    }
    assert "finance.read_records" in rows["finance"] and "finance.read_records" in rows["fpa"]
    assert all("finance.read_records" not in t for k, t in rows.items() if k not in ("finance", "fpa"))
    versions = await admin_conn.fetchval(
        "SELECT count(*) FROM c2c.agent_versions WHERE note LIKE $1",
        "Financial records: finance.read_records (migration 0042) from version %",
    )
    assert versions == 2
