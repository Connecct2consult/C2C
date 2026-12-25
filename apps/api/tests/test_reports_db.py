"""Saved business reports (backlog E9-6) against a real PostgreSQL: the numbers match the records,
every number keeps the ids of its records, roles decide who may create or delete, reports never
change afterwards, and no organisation can see another's."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from tests.conftest import TestUser
from tests.test_business_db import _join, _org

pytestmark = pytest.mark.db

TODAY = datetime.now(UTC).date()


async def _post(client, user: TestUser, path: str, body: dict) -> dict:  # type: ignore[no-untyped-def, type-arg]
    r = await client.post(path, json=body, headers=user.headers)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def _backdate(admin_conn, table: str, record_id: str, when: datetime) -> None:  # type: ignore[no-untyped-def]
    await admin_conn.execute(
        f"UPDATE c2c.{table} SET created_at = $1 WHERE id = $2",  # noqa: S608 — fixed table names
        when,
        uuid.UUID(record_id),
    )


async def test_report_counts_lists_and_links(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("rep-owner")
    org = await _org(client, owner, "Report Co")
    base = f"/v1/orgs/{org}"
    start, end = TODAY - timedelta(days=30), TODAY - timedelta(days=1)
    inside = datetime.combine(start + timedelta(days=3), datetime.min.time(), UTC)
    before = datetime.combine(start, datetime.min.time(), UTC) - timedelta(minutes=1)

    cl = await _post(client, owner, f"{base}/clients", {"name": "Northwind"})
    old_cl = await _post(client, owner, f"{base}/clients", {"name": "Old Client"})
    pr = await _post(
        client,
        owner,
        f"{base}/projects",
        {"name": "Payroll", "client_id": cl["id"], "due_date": str(start + timedelta(days=5))},
    )
    done = await _post(
        client,
        owner,
        f"{base}/projects",
        {"name": "Audit", "status": "completed", "due_date": str(start + timedelta(days=6))},
    )
    late = await _post(
        client,
        owner,
        f"{base}/deliverables",
        {"title": "Ledger", "project_id": pr["id"], "due_date": str(TODAY - timedelta(days=2))},
    )
    rq1 = await _post(
        client,
        owner,
        f"{base}/service-requests",
        {"title": "Payroll review", "category": "advisory", "priority": "high"},
    )
    rq2 = await _post(client, owner, f"{base}/service-requests", {"title": "Chatbot", "category": "ai"})
    today_rq = await _post(client, owner, f"{base}/service-requests", {"title": "Made today", "category": "ai"})

    for table, rid in (
        ("clients", cl["id"]),
        ("projects", pr["id"]),
        ("projects", done["id"]),
        ("deliverables", late["id"]),
        ("service_requests", rq1["id"]),
        ("service_requests", rq2["id"]),
    ):
        await _backdate(admin_conn, table, rid, inside)
    await _backdate(admin_conn, "clients", old_cl["id"], before)  # one minute before the period starts

    r = await client.post(
        f"{base}/reports",
        json={"title": "  Last 30 days ", "period_start": str(start), "period_end": str(end)},
        headers=owner.headers,
    )
    assert r.status_code == 201, r.text
    rep = r.json()
    assert rep["title"] == "Last 30 days"
    c = rep["content"]
    m = c["metrics"]
    assert c["version"] == 2 and c["generated_on"] == str(TODAY) and c["truncated"] == []
    created = (m["clients_created"], m["projects_created"], m["requests_created"], m["deliverables_created"])
    assert created == (1, 2, 2, 1)
    assert m["requests_by_category"] == {"advisory": 1, "ai": 1}  # today's request is outside the period
    assert m["requests_by_priority"] == {"high": 1, "normal": 1}
    assert (m["projects_due"], m["projects_due_finished"]) == (2, 1)
    assert (m["deliverables_due"], m["deliverables_due_finished"]) == (1, 0)  # due two days ago, not finished
    assert m["overdue_open"] == 2  # the open project and the deliverable, both past due (the done one is not)
    assert m["status_now"]["service_requests"] == {"submitted": 3}
    assert m["status_now"]["clients"] == {"active": 2}

    lists = c["lists"]
    assert [i["id"] for i in lists["clients_created"]] == [cl["id"]]
    assert {i["id"] for i in lists["requests_created"]} == {rq1["id"], rq2["id"]}
    assert today_rq["id"] not in {i["id"] for i in lists["requests_created"]}
    assert [(i["kind"], i["id"]) for i in lists["due_in_period"]] == [
        ("project", pr["id"]),
        ("project", done["id"]),
        ("deliverable", late["id"]),
    ]
    assert [(i["kind"], i["id"], i["date"]) for i in lists["overdue_open"]] == [
        ("project", pr["id"], str(start + timedelta(days=5))),
        ("deliverable", late["id"], str(TODAY - timedelta(days=2))),
    ]
    assert lists["requests_created"][0]["date"] == str(inside.date())

    # Saved, listed and opened as it was made: later changes do not alter it.
    await client.patch(f"{base}/service-requests/{rq1['id']}", json={"status": "completed"}, headers=owner.headers)
    again = (await client.get(f"{base}/reports/{rep['id']}", headers=owner.headers)).json()
    assert again["content"] == c
    page = (await client.get(f"{base}/reports", headers=owner.headers)).json()
    assert page["total"] == 1 and page["items"][0]["id"] == rep["id"] and "content" not in page["items"][0]

    assert (await client.delete(f"{base}/reports/{rep['id']}", headers=owner.headers)).status_code == 204
    assert (await client.get(f"{base}/reports/{rep['id']}", headers=owner.headers)).status_code == 404

    actions = [
        (row["action"], row["metadata"])
        for row in await admin_conn.fetch(
            "SELECT action, metadata::text FROM c2c.audit_logs "
            "WHERE org_id = $1 AND action LIKE 'business.report.%' ORDER BY id",
            uuid.UUID(org),
        )
    ]
    assert [a for a, _ in actions] == ["business.report.created", "business.report.deleted"]
    assert all("Last 30" not in meta for _, meta in actions)  # ids only


async def test_report_period_validation(client) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("rep-valid")
    org = await _org(client, owner)
    path = f"/v1/orgs/{org}/reports"

    async def status(body: dict) -> int:  # type: ignore[type-arg]
        return int((await client.post(path, json=body, headers=owner.headers)).status_code)

    ok = {"title": "December", "period_start": str(TODAY), "period_end": str(TODAY)}
    assert await status(ok) == 201
    assert await status({**ok, "period_end": str(TODAY - timedelta(days=1))}) == 422
    assert await status({**ok, "period_start": str(TODAY - timedelta(days=400))}) == 422
    future = {**ok, "period_start": str(TODAY + timedelta(days=1)), "period_end": str(TODAY + timedelta(days=2))}
    assert await status(future) == 400
    assert await status({**ok, "title": " x "}) == 422
    assert await status({**ok, "extra": 1}) == 422


async def test_report_roles(client) -> None:  # type: ignore[no-untyped-def]
    owner, viewer, staff = TestUser("rep-own2"), TestUser("rep-view"), TestUser("rep-emp")
    org = await _org(client, owner)
    await _join(client, owner, org, viewer, "read_only_viewer")
    await _join(client, owner, org, staff, "standard_employee")
    path = f"/v1/orgs/{org}/reports"
    body = {"title": "Week", "period_start": str(TODAY - timedelta(days=6)), "period_end": str(TODAY)}

    assert (await client.post(path, json=body, headers=viewer.headers)).status_code == 403
    rep = await _post(client, staff, path, body)
    assert (await client.get(path, headers=viewer.headers)).json()["total"] == 1
    assert (await client.get(f"{path}/{rep['id']}", headers=viewer.headers)).status_code == 200
    assert (await client.delete(f"{path}/{rep['id']}", headers=staff.headers)).status_code == 403
    assert (await client.delete(f"{path}/{rep['id']}", headers=viewer.headers)).status_code == 403
    assert (await client.delete(f"{path}/{rep['id']}", headers=owner.headers)).status_code == 204


async def test_reports_stay_inside_their_organisation(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("rep-a"), TestUser("rep-b")
    org_a, org_b = await _org(client, a, "Alpha Reports"), await _org(client, b, "Beta Reports")
    await _post(client, a, f"/v1/orgs/{org_a}/service-requests", {"title": "Secret request"})
    body = {"title": "Alpha month", "period_start": str(TODAY - timedelta(days=29)), "period_end": str(TODAY)}
    rep = await _post(client, a, f"/v1/orgs/{org_a}/reports", body)
    assert rep["content"]["metrics"]["requests_created"] == 1

    # B's report counts nothing of A's.
    rep_b = await _post(client, b, f"/v1/orgs/{org_b}/reports", body)
    assert rep_b["content"]["metrics"]["requests_created"] == 0
    assert rep_b["content"]["metrics"]["status_now"]["service_requests"] == {}

    # A's report through A's organisation (B is not a member) or through B's own: not found.
    assert (await client.get(f"/v1/orgs/{org_a}/reports", headers=b.headers)).status_code == 404
    assert (await client.get(f"/v1/orgs/{org_b}/reports/{rep['id']}", headers=b.headers)).status_code == 404
    assert (await client.delete(f"/v1/orgs/{org_b}/reports/{rep['id']}", headers=b.headers)).status_code == 404

    # The database itself: no context shows nothing; nobody may edit a report, even its maker.
    assert await app_conn.fetchval("SELECT count(*) FROM c2c.business_reports") == 0
    with pytest.raises(Exception, match="permission denied"):
        await app_conn.execute("UPDATE c2c.business_reports SET title = 'changed'")


async def test_report_lists_are_capped_but_counts_are_complete(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("rep-many")
    org = await _org(client, owner)
    me = (await client.get("/v1/me", headers=owner.headers)).json()["id"]
    await admin_conn.execute(
        "INSERT INTO c2c.clients (org_id, name, created_by) "
        "SELECT $1, 'Client ' || g, $2 FROM generate_series(1, 105) g",
        uuid.UUID(org),
        uuid.UUID(me),
    )
    body = {"title": "Today", "period_start": str(TODAY), "period_end": str(TODAY)}
    c = (await _post(client, owner, f"/v1/orgs/{org}/reports", body))["content"]
    assert c["metrics"]["clients_created"] == 105
    assert len(c["lists"]["clients_created"]) == 100
    assert c["truncated"] == ["clients_created"]


async def test_metric_definitions_hide_staff_areas_from_customers(client) -> None:  # type: ignore[no-untyped-def]
    person = TestUser("metrics-reader")
    await _org(client, person)
    r = await client.get("/v1/metrics", headers=person.headers)
    assert r.status_code == 200
    areas = {m["area"] for m in r.json()}
    assert areas == {"company", "reports", "credits"}
    assert all("fields" not in m for m in r.json())
