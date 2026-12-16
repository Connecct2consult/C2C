"""Sales pipeline (CRM) and founder overview, against real PostgreSQL: staff-only access, lead rules,
activities, website enquiry -> lead, summary numbers, and Row Level Security."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import asyncpg
import pytest

from c2c_api import cli
from tests.conftest import TestUser

pytestmark = pytest.mark.db
S = "/v1/platform/sales"


async def _staff(client, monkeypatch, database, label: str, role: str) -> TestUser:  # type: ignore[no-untyped-def]
    person = TestUser(label)
    await client.get("/v1/me", headers=person.headers)  # first sign-in creates the user
    monkeypatch.setenv("MIGRATION_DATABASE_URL", database["owner_url"])
    await cli.grant(person.email, role)
    return person


async def test_only_staff_with_two_factor_reach_the_pipeline(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    customer = TestUser("sales-cust")
    await client.get("/v1/me", headers=customer.headers)
    for path in (f"{S}/leads", f"{S}/summary", f"{S}/staff", "/v1/platform/overview"):
        assert (await client.get(path, headers=customer.mfa_headers)).status_code == 403, path
    assert (await client.post(f"{S}/leads", json={"name": "Nope"}, headers=customer.mfa_headers)).status_code == 403

    emp = await _staff(client, monkeypatch, database, "sales-emp-a", "internal_employee")
    try:
        r = await client.get(f"{S}/leads", headers=emp.headers)
        assert r.json()["error"]["code"] == "mfa_required"
        assert (await client.get(f"{S}/leads", headers=emp.mfa_headers)).status_code == 200
    finally:
        await cli.revoke(emp.email)


async def test_lead_rules_activities_and_deletion(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    emp = await _staff(client, monkeypatch, database, "sales-emp", "internal_employee")
    boss = await _staff(client, monkeypatch, database, "sales-boss", "platform_owner")
    try:
        h = emp.mfa_headers
        r = await client.post(
            f"{S}/leads",
            json={
                "name": "  Layla Haddad ",
                "company": "Gulf Traders",
                "email": "",
                "interest": "advisory",
                "estimated_value": "12500.50",
                "currency": "aed",
                "next_follow_up": "2027-01-10",
            },
            headers=h,
        )
        assert r.status_code == 201, r.text
        lead = r.json()
        assert lead["name"] == "Layla Haddad" and lead["email"] is None
        assert lead["currency"] == "AED" and lead["estimated_value"] == "12500.50"  # money as a decimal string
        assert lead["stage"] == "new" and lead["closed_at"] is None
        assert lead["owner_id"] == str(emp.id) and lead["owner_name"] == emp.email  # the adder owns it

        bad = [
            ({"name": "X"}, 422),
            ({"name": "Value only", "estimated_value": "10"}, 400),  # needs a currency
            ({"name": "Bad money", "estimated_value": "-1", "currency": "USD"}, 422),
            ({"name": "Bad owner", "owner_id": "00000000-0000-0000-0000-000000000001"}, 400),
            ({"name": "Bad stage", "stage": "maybe"}, 422),
        ]
        for body, code in bad:
            assert (await client.post(f"{S}/leads", json=body, headers=h)).status_code == code, body

        base = f"{S}/leads/{lead['id']}"
        page = (await client.get(f"{S}/leads", params={"q": "gulf"}, headers=h)).json()
        assert [x["id"] for x in page["items"]] == [lead["id"]]
        assert (await client.get(f"{S}/leads", params={"q": "gulf", "stage": "won"}, headers=h)).json()["total"] == 0

        # Moving to won records when it closed; reopening clears it; lost keeps a reason.
        r = await client.patch(base, json={"stage": "won"}, headers=h)
        assert r.status_code == 200 and r.json()["closed_at"] is not None
        r = await client.patch(base, json={"stage": "lost", "lost_reason": "Chose a local firm"}, headers=h)
        assert r.json()["lost_reason"] == "Chose a local firm"
        r = await client.patch(base, json={"stage": "proposal"}, headers=h)
        assert r.json()["closed_at"] is None and r.json()["lost_reason"] is None
        assert (await client.patch(base, json={"name": None}, headers=h)).status_code == 400

        # Activities: logged by whoever did them, newest first; never in the future.
        for kind, summary in (("call", "Intro call"), ("meeting", "Scoped the bookkeeping work")):
            r = await client.post(f"{base}/activities", json={"kind": kind, "summary": summary}, headers=h)
            assert r.status_code == 201, r.text
        future = (datetime.now(UTC) + timedelta(days=2)).isoformat()
        r = await client.post(
            f"{base}/activities", json={"kind": "note", "summary": "x", "happened_at": future}, headers=h
        )
        assert r.status_code == 400
        detail = (await client.get(base, headers=h)).json()
        assert [a["summary"] for a in detail["activities"]] == ["Scoped the bookkeeping work", "Intro call"]
        assert detail["activities"][0]["created_by_name"] == emp.email

        # Employees cannot delete; the platform owner can, and activities go with the lead.
        act = detail["activities"][0]["id"]
        assert (await client.delete(f"{base}/activities/{act}", headers=h)).status_code == 403
        assert (await client.delete(base, headers=h)).status_code == 403
        assert (await client.delete(f"{base}/activities/{act}", headers=boss.mfa_headers)).status_code == 204
        assert (await client.delete(base, headers=boss.mfa_headers)).status_code == 204
        assert (await client.get(base, headers=h)).status_code == 404
    finally:
        await cli.revoke(emp.email)
        await cli.revoke(boss.email)


async def test_enquiry_becomes_lead_once(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    r = await client.post(
        "/v1/public/enquiries",
        json={
            "kind": "consultation",
            "name": "Omar Saleh",
            "email": "omar.lead@example.com",
            "topic": "ai",
            "preferred_times": "Sunday mornings",
            "timezone": "GST",
            "consent": True,
        },
    )
    assert r.status_code == 201, r.text
    enquiry = r.json()["id"]
    emp = await _staff(client, monkeypatch, database, "sales-conv", "internal_employee")
    try:
        h = emp.mfa_headers
        r = await client.post(f"{S}/from-enquiry/{enquiry}", headers=h)
        assert r.status_code == 201, r.text
        lead = r.json()
        assert lead["source"] == "website_consultation" and lead["interest"] == "ai"
        assert lead["enquiry_id"] == enquiry and lead["owner_id"] == str(emp.id)
        assert "Preferred times: Sunday mornings (GST)" in lead["notes"]
        listed = next(e for e in (await client.get("/v1/platform/enquiries", headers=h)).json() if e["id"] == enquiry)
        assert listed["lead_id"] == lead["id"] and listed["status"] == "in_progress"
        r = await client.post(f"{S}/from-enquiry/{enquiry}", headers=h)
        assert r.status_code == 409 and r.json()["error"]["code"] == "enquiry_already_converted"
        r = await client.post(f"{S}/from-enquiry/00000000-0000-0000-0000-000000000002", headers=h)
        assert r.status_code == 404
    finally:
        await cli.revoke(emp.email)


async def test_summary_and_founder_overview(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    emp = await _staff(client, monkeypatch, database, "sales-sum", "internal_employee")
    try:
        h = emp.mfa_headers
        before = (await client.get(f"{S}/summary", headers=h)).json()
        today = datetime.now(UTC).date()
        bodies = [
            {
                "name": "Open overdue",
                "stage": "contacted",
                "next_follow_up": (today - timedelta(days=2)).isoformat(),
                "estimated_value": "1000",
                "currency": "USD",
            },
            {
                "name": "Open soon",
                "stage": "proposal",
                "next_follow_up": (today + timedelta(days=3)).isoformat(),
                "estimated_value": "250.25",
                "currency": "USD",
            },
            {"name": "Won deal", "stage": "won", "next_follow_up": (today - timedelta(days=9)).isoformat()},
            {"name": "Lost deal", "stage": "lost"},
            {"name": "Another win", "stage": "won"},
        ]
        for b in bodies:
            assert (await client.post(f"{S}/leads", json=b, headers=h)).status_code == 201
        after = (await client.get(f"{S}/summary", headers=h)).json()

        def delta(path: str) -> int:
            a: object = after
            b: object = before
            for k in path.split("."):
                a = a.get(k, 0) if isinstance(a, dict) else 0
                b = b.get(k, 0) if isinstance(b, dict) else 0
            return int(a) - int(b)  # type: ignore[call-overload]

        def usd(s: dict) -> Decimal:  # type: ignore[type-arg]
            return Decimal(next((x["amount"] for x in s["open_value"] if x["currency"] == "USD"), "0"))

        assert delta("open_leads") == 2 and delta("by_stage.won") == 2 and delta("by_stage.lost") == 1
        assert delta("follow_ups_overdue") == 1 and delta("follow_ups_next_7_days") == 1  # closed leads excluded
        assert delta("new_last_30_days") == 5 and delta("conversion_all_time.won") == 2
        assert usd(after) - usd(before) == Decimal("1250.25")
        rate = after["conversion_all_time"]
        assert rate["rate"] == round(rate["won"] / (rate["won"] + rate["lost"]), 4)
        overdue = (await client.get(f"{S}/leads", params={"follow_up": "overdue"}, headers=h)).json()
        names = [x["name"] for x in overdue["items"]]
        assert "Open overdue" in names and "Won deal" not in names

        ov = (await client.get("/v1/platform/overview", headers=h)).json()
        assert ov["customers"]["active_organisations"] >= 0 and ov["enquiries"] is not None
        assert ov["sales"]["open_leads"] == after["open_leads"]
    finally:
        await cli.revoke(emp.email)


async def test_database_hides_leads_without_staff_permission(app_conn) -> None:  # type: ignore[no-untyped-def]
    assert await app_conn.fetch("SELECT * FROM c2c.sales_leads") == []  # no user context: no rows
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app_conn.execute("INSERT INTO c2c.sales_leads (name) VALUES ('Sneaky')")
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app_conn.fetch("SELECT * FROM c2c.platform_staff()")
