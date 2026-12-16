"""Business records (clients, projects, service requests, deliverables) against a real PostgreSQL:
CRUD, search and filters, role permissions, links, and isolation between organisations."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from tests.conftest import TestUser

pytestmark = pytest.mark.db


async def _org(client, user: TestUser, name: str = "Records Co") -> str:  # type: ignore[no-untyped-def]
    r = await client.post("/v1/orgs", json={"name": name}, headers=user.headers)
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def _join(client, owner: TestUser, org_id: str, person: TestUser, role: str) -> None:  # type: ignore[no-untyped-def]
    r = await client.post(
        f"/v1/orgs/{org_id}/invitations", json={"email": person.email, "role": role}, headers=owner.headers
    )
    assert r.status_code == 201, r.text
    token = r.json()["accept_url"].rsplit("/", 1)[1]
    r = await client.post("/v1/invitations/accept", json={"token": token}, headers=person.headers)
    assert r.status_code == 200, r.text


async def test_client_crud_search_filter_and_audit(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("biz-owner")
    org = await _org(client, owner)
    base = f"/v1/orgs/{org}/clients"

    r = await client.post(
        base, json={"name": "  Northwind Ltd ", "email": "ops@example.com", "phone": ""}, headers=owner.headers
    )
    assert r.status_code == 201, r.text
    nw = r.json()
    assert nw["name"] == "Northwind Ltd" and nw["phone"] is None and nw["status"] == "active"
    r = await client.post(base, json={"name": "Contoso", "status": "lead"}, headers=owner.headers)
    assert r.status_code == 201

    page = (await client.get(base, headers=owner.headers)).json()
    assert page["total"] == 2
    assert [c["name"] for c in page["items"]] == ["Contoso", "Northwind Ltd"]  # newest first
    assert (await client.get(base, params={"q": "north"}, headers=owner.headers)).json()["total"] == 1
    assert (await client.get(base, params={"q": "ops@"}, headers=owner.headers)).json()["total"] == 1
    assert (await client.get(base, params={"q": "%"}, headers=owner.headers)).json()[
        "total"
    ] == 0  # literal, not wildcard
    leads = (await client.get(base, params={"status": "lead"}, headers=owner.headers)).json()
    assert [c["name"] for c in leads["items"]] == ["Contoso"]
    assert (await client.get(base, params={"status": "bogus"}, headers=owner.headers)).status_code == 422

    r = await client.patch(f"{base}/{nw['id']}", json={"status": "inactive", "notes": "Paused"}, headers=owner.headers)
    assert r.status_code == 200 and r.json()["status"] == "inactive" and r.json()["notes"] == "Paused"
    r = await client.patch(f"{base}/{nw['id']}", json={"name": None}, headers=owner.headers)
    assert r.status_code == 400
    r = await client.patch(f"{base}/{nw['id']}", json={"unknown": 1}, headers=owner.headers)
    assert r.status_code == 422

    assert (await client.delete(f"{base}/{nw['id']}", headers=owner.headers)).status_code == 204
    assert (await client.get(f"{base}/{nw['id']}", headers=owner.headers)).status_code == 404

    actions = [
        (row["action"], row["metadata"])
        for row in await admin_conn.fetch(
            "SELECT action, metadata::text FROM c2c.audit_logs "
            "WHERE org_id = $1 AND action LIKE 'business.%' ORDER BY id",
            uuid.UUID(org),
        )
    ]
    assert [a for a, _ in actions] == [
        "business.client.created",
        "business.client.created",
        "business.client.updated",
        "business.client.deleted",
    ]
    assert all("Northwind" not in m and "example.com" not in m for _, m in actions)  # ids only, no contact details


async def test_other_organisations_cannot_see_or_link_records(client) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("biz-a"), TestUser("biz-b")
    org_a, org_b = await _org(client, a, "Alpha"), await _org(client, b, "Beta")
    cl = (await client.post(f"/v1/orgs/{org_a}/clients", json={"name": "Secret Client"}, headers=a.headers)).json()
    pr = (await client.post(f"/v1/orgs/{org_a}/projects", json={"name": "Secret Project"}, headers=a.headers)).json()

    # Through A's organisation: B is not a member, so the organisation does not exist for B.
    for path in (f"/clients/{cl['id']}", "/clients", f"/projects/{pr['id']}", "/business/summary"):
        assert (await client.get(f"/v1/orgs/{org_a}{path}", headers=b.headers)).status_code == 404
    assert (
        await client.patch(f"/v1/orgs/{org_a}/clients/{cl['id']}", json={"name": "Hacked"}, headers=b.headers)
    ).status_code == 404

    # Through B's own organisation: A's record ids lead nowhere and cannot be linked.
    assert (await client.get(f"/v1/orgs/{org_b}/clients/{cl['id']}", headers=b.headers)).status_code == 404
    assert (await client.delete(f"/v1/orgs/{org_b}/projects/{pr['id']}", headers=b.headers)).status_code == 404
    assert (await client.get(f"/v1/orgs/{org_b}/clients", headers=b.headers)).json()["total"] == 0
    r = await client.post(f"/v1/orgs/{org_b}/projects", json={"name": "Mine", "client_id": cl["id"]}, headers=b.headers)
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_client_id"
    r = await client.post(
        f"/v1/orgs/{org_b}/deliverables", json={"title": "Steal", "project_id": pr["id"]}, headers=b.headers
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_project_id"


async def test_role_permissions(client) -> None:  # type: ignore[no-untyped-def]
    owner, viewer, employee, manager = (
        TestUser("biz-own"),
        TestUser("biz-view"),
        TestUser("biz-emp"),
        TestUser("biz-mgr"),
    )
    org = await _org(client, owner)
    await _join(client, owner, org, viewer, "read_only_viewer")
    await _join(client, owner, org, employee, "standard_employee")
    await _join(client, owner, org, manager, "department_manager")
    base = f"/v1/orgs/{org}/service-requests"

    r = await client.post(base, json={"title": "Monthly bookkeeping", "category": "advisory"}, headers=employee.headers)
    assert r.status_code == 201, r.text
    req = r.json()
    assert req["status"] == "submitted" and req["priority"] == "normal"

    # Viewers read but cannot change anything.
    assert (await client.get(base, headers=viewer.headers)).json()["total"] == 1
    assert (await client.post(base, json={"title": "Nope"}, headers=viewer.headers)).status_code == 403
    assert (
        await client.patch(f"{base}/{req['id']}", json={"priority": "high"}, headers=viewer.headers)
    ).status_code == 403

    # Employees edit but cannot delete; managers can delete.
    r = await client.patch(f"{base}/{req['id']}", json={"priority": "urgent"}, headers=employee.headers)
    assert r.status_code == 200 and r.json()["priority"] == "urgent"
    assert (await client.delete(f"{base}/{req['id']}", headers=employee.headers)).status_code == 403
    assert (await client.delete(f"{base}/{req['id']}", headers=manager.headers)).status_code == 204


async def test_links_dates_deletion_rules_and_summary(client) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("biz-links")
    org = await _org(client, owner)
    v1 = f"/v1/orgs/{org}"
    cl = (await client.post(f"{v1}/clients", json={"name": "Fabrikam"}, headers=owner.headers)).json()

    r = await client.post(
        f"{v1}/projects",
        json={"name": "Year-end", "client_id": cl["id"], "start_date": "2027-02-01", "due_date": "2027-01-01"},
        headers=owner.headers,
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_dates"
    r = await client.post(
        f"{v1}/projects",
        json={"name": "Year-end", "client_id": cl["id"], "status": "active", "due_date": "2027-01-31"},
        headers=owner.headers,
    )
    assert r.status_code == 201
    pr = r.json()
    assert pr["client_name"] == "Fabrikam" and pr["due_date"] == "2027-01-31"
    assert (await client.get(f"{v1}/projects", params={"client_id": cl["id"]}, headers=owner.headers)).json()[
        "total"
    ] == 1

    d = (
        await client.post(
            f"{v1}/deliverables", json={"title": "Accounts pack", "project_id": pr["id"]}, headers=owner.headers
        )
    ).json()
    assert d["project_name"] == "Year-end" and d["status"] == "not_started"
    sr = (
        await client.post(
            f"{v1}/service-requests", json={"title": "Tax review", "project_id": pr["id"]}, headers=owner.headers
        )
    ).json()
    assert sr["project_name"] == "Year-end"

    summary = (await client.get(f"{v1}/business/summary", headers=owner.headers)).json()
    assert summary == {
        "clients": {"active": 1},
        "projects": {"active": 1},
        "service_requests": {"submitted": 1},
        "deliverables": {"not_started": 1},
    }

    # A project with deliverables cannot be deleted; once they are gone it can, and its requests stay.
    r = await client.delete(f"{v1}/projects/{pr['id']}", headers=owner.headers)
    assert r.status_code == 409
    assert (await client.delete(f"{v1}/deliverables/{d['id']}", headers=owner.headers)).status_code == 204
    # Deleting the client keeps the project, unlinked.
    assert (await client.delete(f"{v1}/clients/{cl['id']}", headers=owner.headers)).status_code == 204
    assert (await client.get(f"{v1}/projects/{pr['id']}", headers=owner.headers)).json()["client_id"] is None
    assert (await client.delete(f"{v1}/projects/{pr['id']}", headers=owner.headers)).status_code == 204
    kept = (await client.get(f"{v1}/service-requests/{sr['id']}", headers=owner.headers)).json()
    assert kept["project_id"] is None and kept["project_name"] is None


async def test_dashboard_shows_only_real_open_work(client) -> None:  # type: ignore[no-untyped-def]
    owner, viewer, stranger = TestUser("dash-own"), TestUser("dash-view"), TestUser("dash-other")
    org = await _org(client, owner)
    other = await _org(client, stranger, "Other Co")
    await _join(client, owner, org, viewer, "read_only_viewer")
    v1 = f"/v1/orgs/{org}"
    today = datetime.now(UTC).date()

    def day(n: int) -> str:
        return (today + timedelta(days=n)).isoformat()

    async def post(path: str, body: dict) -> dict:  # type: ignore[type-arg]
        r = await client.post(f"{v1}/{path}", json=body, headers=owner.headers)
        assert r.status_code == 201, r.text
        return r.json()  # type: ignore[no-any-return]

    empty = (await client.get(f"{v1}/business/dashboard", headers=owner.headers)).json()
    assert empty["due"] == [] and empty["open_requests"] == [] and empty["summary"]["clients"] == {}
    assert empty["today"] == today.isoformat() and empty["due_window_days"] == 14

    cl = await post("clients", {"name": "Northwind"})
    late = await post(
        "projects", {"name": "Late project", "client_id": cl["id"], "status": "active", "due_date": day(-3)}
    )
    await post("projects", {"name": "Far project", "due_date": day(40)})  # outside the window
    await post("projects", {"name": "Done project", "status": "completed", "due_date": day(1)})  # finished
    await post("projects", {"name": "Undated project"})
    soon = await post("deliverables", {"title": "Pack", "project_id": late["id"], "due_date": day(5)})
    await post("deliverables", {"title": "Sent", "project_id": late["id"], "status": "delivered", "due_date": day(2)})
    await post("service-requests", {"title": "Closed one", "status": "closed"})
    req = await post("service-requests", {"title": "Open one", "project_id": late["id"]})
    # Another company's due work never appears.
    r = await client.post(
        f"/v1/orgs/{other}/projects", json={"name": "Not yours", "due_date": day(1)}, headers=stranger.headers
    )
    assert r.status_code == 201

    dash = (await client.get(f"{v1}/business/dashboard", headers=viewer.headers)).json()
    assert [(i["kind"], i["title"]) for i in dash["due"]] == [("project", "Late project"), ("deliverable", "Pack")]
    assert dash["due"][0]["client_name"] == "Northwind" and dash["due"][0]["due_date"] == day(-3)
    assert dash["due"][1]["id"] == soon["id"] and dash["due"][1]["project_name"] == "Late project"
    assert [r["id"] for r in dash["open_requests"]] == [req["id"]]
    assert dash["open_requests"][0]["project_name"] == "Late project"
    assert dash["summary"]["projects"] == {"active": 1, "planned": 2, "completed": 1}
    assert (await client.get(f"/v1/orgs/{other}/business/dashboard", headers=owner.headers)).status_code == 404


async def test_database_hides_records_without_context(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("biz-rls")
    org = await _org(client, owner)
    await client.post(f"/v1/orgs/{org}/clients", json={"name": "Hidden"}, headers=owner.headers)
    for table in ("clients", "projects", "service_requests", "deliverables"):
        assert await app_conn.fetchval(f"SELECT count(*) FROM c2c.{table}") == 0  # noqa: S608 — fixed table names
    # Right organisation but a user who is not a member: still nothing.
    await app_conn.execute("SELECT set_config('app.current_org_id', $1, false)", org)
    await app_conn.execute("SELECT set_config('app.current_user_id', $1, false)", str(uuid.uuid4()))
    assert await app_conn.fetchval("SELECT count(*) FROM c2c.clients") == 0
