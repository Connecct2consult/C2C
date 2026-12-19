"""Notifications and global search, against real PostgreSQL: who is told about what, reading and
muting, notifications vanishing when someone leaves, the database refusing direct or cross-
organisation notifications, and search never crossing organisations."""

import asyncpg
import pytest

from c2c_api import cli
from tests.conftest import TestUser

pytestmark = pytest.mark.db
ME = "/v1/me/notifications"


async def _staff(client, monkeypatch, database, label: str, role: str) -> TestUser:  # type: ignore[no-untyped-def]
    person = TestUser(label)
    await client.get("/v1/me", headers=person.headers)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", database["owner_url"])
    await cli.grant(person.email, role)
    return person


async def _org(client, owner: TestUser, name: str) -> str:  # type: ignore[no-untyped-def]
    r = await client.post("/v1/orgs", json={"name": name}, headers=owner.headers)
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def _join(client, org: str, owner: TestUser, person: TestUser, role: str) -> str:  # type: ignore[no-untyped-def]
    await client.get("/v1/me", headers=person.headers)
    r = await client.post(
        f"/v1/orgs/{org}/invitations", json={"email": person.email, "role": role}, headers=owner.headers
    )
    token = r.json()["accept_url"].rsplit("/", 1)[1]
    assert (
        await client.post("/v1/invitations/accept", json={"token": token}, headers=person.headers)
    ).status_code == 200
    members = (await client.get(f"/v1/orgs/{org}/members", headers=owner.headers)).json()
    return str(next(m["id"] for m in members if m["email"] == person.email))


async def _mine(client, person: TestUser) -> list[dict]:  # type: ignore[no-untyped-def, type-arg]
    r = await client.get(ME, headers=person.headers)
    assert r.status_code == 200, r.text
    return list(r.json()["items"])


async def test_members_are_told_about_their_organisation(client) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("ntf-owner")
    member = TestUser("ntf-member")
    org = await _org(client, owner, "Notify Co")
    member_id = await _join(client, org, owner, member, "standard_employee")

    # A member submits a request: the owner is told, the member (who did it) is not.
    r = await client.post(f"/v1/orgs/{org}/service-requests", json={"title": "Payroll review"}, headers=member.headers)
    request_id = r.json()["id"]
    owner_items = await _mine(client, owner)
    assert [(n["kind"], n["subject"], n["org_name"]) for n in owner_items] == [
        ("request.created", "Payroll review", "Notify Co")
    ]
    assert owner_items[0]["entity_id"] == request_id
    assert await _mine(client, member) == []

    # Status changes go to the person who submitted it; other edits do not notify.
    h = owner.headers
    await client.patch(f"/v1/orgs/{org}/service-requests/{request_id}", json={"priority": "high"}, headers=h)
    assert await _mine(client, member) == []
    await client.patch(f"/v1/orgs/{org}/service-requests/{request_id}", json={"status": "in_progress"}, headers=h)
    items = await _mine(client, member)
    assert [(n["kind"], n["detail"]) for n in items] == [("request.status", "in_progress")]

    # Delivered deliverables, once; role changes to the person concerned.
    r = await client.post(f"/v1/orgs/{org}/projects", json={"name": "Quarterly close"}, headers=h)
    r = await client.post(
        f"/v1/orgs/{org}/deliverables", json={"title": "Q3 pack", "project_id": r.json()["id"]}, headers=h
    )
    deliverable = r.json()["id"]
    await client.patch(f"/v1/orgs/{org}/deliverables/{deliverable}", json={"status": "delivered"}, headers=h)
    await client.patch(f"/v1/orgs/{org}/deliverables/{deliverable}", json={"title": "Q3 pack v2"}, headers=h)
    await client.patch(f"/v1/orgs/{org}/members/{member_id}", json={"role": "department_manager"}, headers=h)
    page = (await client.get(ME, headers=member.headers)).json()
    assert [n["kind"] for n in page["items"]] == ["member.role", "deliverable.delivered", "request.status"]
    assert page["items"][0]["detail"] == "department_manager" and page["unread"] == 3

    # Reading: one, then all; someone else's notification cannot be touched.
    first = page["items"][0]["id"]
    assert (await client.post(f"{ME}/{first}/read", headers=member.headers)).status_code == 204
    assert (await client.get(f"{ME}/unread-count", headers=member.headers)).json() == {"unread": 2}
    assert (await client.post(f"{ME}/{first}/read", headers=owner.headers)).status_code == 404
    assert (await client.post(f"{ME}/read-all", headers=member.headers)).json() == {"updated": 2}
    assert (await client.get(f"{ME}?unread_only=true", headers=member.headers)).json()["total"] == 0

    # Switching a kind off stops it; staff kinds are not offered to non-staff.
    prefs = (await client.get("/v1/me/notification-preferences", headers=member.headers)).json()
    assert {p["kind"] for p in prefs} == {
        "request.created",
        "request.status",
        "deliverable.delivered",
        "member.role",
        "support.granted",
        "support.ended",
        "support.viewed",
        "approval.requested",
        "approval.decided",
    }
    r = await client.put(
        "/v1/me/notification-preferences",
        json={"preferences": [{"kind": "request.status", "in_app": False}, {"kind": "staff.enquiry", "in_app": False}]},
        headers=member.headers,
    )
    assert {p["kind"]: p["in_app"] for p in r.json()}["request.status"] is False
    await client.patch(f"/v1/orgs/{org}/service-requests/{request_id}", json={"status": "closed"}, headers=h)
    assert (await client.get(ME, headers=member.headers)).json()["total"] == 3

    # After leaving the organisation, its notifications are gone from view.
    assert (await client.delete(f"/v1/orgs/{org}/members/{member_id}", headers=h)).status_code == 204
    assert await _mine(client, member) == []


async def test_support_access_notifies_owners_and_admins(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("ntf-sup-owner")
    admin = TestUser("ntf-sup-admin")
    viewer = TestUser("ntf-sup-viewer")
    org = await _org(client, owner, "Support Notify Co")
    await _join(client, org, owner, admin, "org_admin")
    await _join(client, org, owner, viewer, "read_only_viewer")
    emp = await _staff(client, monkeypatch, database, "ntf-sup-emp", "internal_employee")
    try:
        r = await client.post(
            f"/v1/orgs/{org}/support/grants", json={"reason": "Check our reports", "hours": 1}, headers=owner.headers
        )
        grant = r.json()["id"]
        for _ in range(2):  # two looks, one notice
            assert (await client.get(f"/v1/platform/support/orgs/{org}", headers=emp.mfa_headers)).status_code == 200
        await client.post(f"/v1/orgs/{org}/support/grants/{grant}/end", headers=admin.headers)
        assert [(n["kind"], n["entity_id"]) for n in await _mine(client, owner)] == [
            ("support.ended", grant),
            ("support.viewed", grant),
        ]
        assert [n["kind"] for n in await _mine(client, admin)] == ["support.viewed", "support.granted"]
        assert await _mine(client, viewer) == []  # no support.manage
        assert await _mine(client, emp) == []
    finally:
        await cli.revoke(emp.email)


async def test_staff_are_told_about_enquiries_and_their_leads(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    emp = await _staff(client, monkeypatch, database, "ntf-emp", "internal_employee")
    admin = await _staff(client, monkeypatch, database, "ntf-admin", "platform_admin")
    try:
        r = await client.post(
            "/v1/public/enquiries",
            json={
                "kind": "contact",
                "name": "Synthetic Visitor",
                "email": "ntf-visitor@example.com",
                "topic": "advisory",
                "message": "We would like help with monthly management accounts.",
                "consent": True,
            },
        )
        assert r.status_code == 201, r.text
        enquiry = r.json()["id"]
        items = await _mine(client, emp)
        assert [(n["kind"], n["entity_id"], n["subject"], n["org_id"]) for n in items] == [
            ("staff.enquiry", enquiry, None, None)
        ]
        r = await client.post(
            "/v1/platform/sales/leads",
            json={"name": "Lead For Emp", "owner_id": str(emp.id)},
            headers=admin.mfa_headers,
        )
        assert r.status_code == 201, r.text
        lead = r.json()["id"]
        assert [(n["kind"], n["entity_id"]) for n in (await _mine(client, emp))[:1]] == [("staff.lead_assigned", lead)]
        assert "staff.lead_assigned" not in [n["kind"] for n in await _mine(client, admin)]
        prefs = (await client.get("/v1/me/notification-preferences", headers=emp.headers)).json()
        assert {"staff.enquiry", "staff.lead_assigned"} <= {p["kind"] for p in prefs}

        # Once no longer staff, staff notifications disappear.
        await cli.revoke(emp.email)
        assert await _mine(client, emp) == []
    finally:
        await cli.revoke(emp.email)
        await cli.revoke(admin.email)


async def test_database_refuses_direct_and_cross_org_notifications(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    a = TestUser("ntf-db-a")
    b = TestUser("ntf-db-b")
    org_a = await _org(client, a, "Org A Notify")
    org_b = await _org(client, b, "Org B Notify")

    async def as_a(org: str, sql: str, *args: object) -> None:
        async with app_conn.transaction():
            await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(a.id))
            await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", org)
            await app_conn.execute(sql, *args)

    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await as_a(org_a, "INSERT INTO c2c.notifications (user_id, kind) VALUES ($1, 'staff.enquiry')", b.id)
    # Another organisation's members, as context or as the target: refused.
    notify = "SELECT c2c.notify_org($1, 'request.created', 'business.read', NULL, 'x', NULL)"
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await as_a(org_a, notify, org_b)
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await as_a(org_b, notify, org_b)
    with pytest.raises(asyncpg.InvalidParameterValueError):
        await as_a(org_a, "SELECT c2c.notify_org($1, 'staff.enquiry', 'business.read', NULL, NULL, NULL)", org_a)
    with pytest.raises(asyncpg.InvalidParameterValueError):
        await as_a(org_a, "SELECT c2c.notify_staff('request.created', 'platform.orgs.read', NULL)")
    with pytest.raises(asyncpg.InvalidParameterValueError):
        await as_a(org_a, "SELECT c2c.notify_staff('staff.enquiry', 'business.read', NULL)")
    assert await _mine(client, b) == []


async def test_search_stays_inside_each_persons_organisations(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    a = TestUser("srch-a")
    b = TestUser("srch-b")
    org_a = await _org(client, a, "Search A")
    org_b = await _org(client, b, "Search B")
    await client.post(f"/v1/orgs/{org_a}/clients", json={"name": "Northwind 100% Ltd"}, headers=a.headers)
    await client.post(f"/v1/orgs/{org_a}/projects", json={"name": "Northwind audit"}, headers=a.headers)
    await client.post(f"/v1/orgs/{org_b}/clients", json={"name": "Northwind Secret"}, headers=b.headers)
    for i in range(7):
        await client.post(
            f"/v1/orgs/{org_a}/service-requests", json={"title": f"Northwind task {i}"}, headers=a.headers
        )

    r = await client.get("/v1/search", params={"q": "northwind"}, headers=a.headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [o["org_name"] for o in body["orgs"]] == ["Search A"]
    found = body["orgs"][0]
    assert [c["title"] for c in found["clients"]["items"]] == ["Northwind 100% Ltd"]
    assert [p["title"] for p in found["projects"]["items"]] == ["Northwind audit"]
    assert len(found["service_requests"]["items"]) == 5 and found["service_requests"]["more"] is True
    assert body["staff"] is None
    # Wildcards are matched literally; nothing found means no groups.
    pct = (await client.get("/v1/search", params={"q": "100%"}, headers=a.headers)).json()
    assert [c["title"] for c in pct["orgs"][0]["clients"]["items"]] == ["Northwind 100% Ltd"]
    assert (await client.get("/v1/search", params={"q": "secret"}, headers=a.headers)).json()["orgs"] == []
    assert (await client.get("/v1/search", params={"q": "n"}, headers=a.headers)).status_code == 422

    # Staff with two-factor also search leads, enquiries and organisation names; without it, not.
    emp = await _staff(client, monkeypatch, database, "srch-emp", "internal_employee")
    try:
        await client.post("/v1/platform/sales/leads", json={"name": "Northwind Prospect"}, headers=emp.mfa_headers)
        staff = (await client.get("/v1/search", params={"q": "northwind"}, headers=emp.mfa_headers)).json()["staff"]
        assert [lead["title"] for lead in staff["leads"]["items"]] == ["Northwind Prospect"]
        assert staff["orgs"]["items"] == []  # organisation names only, not their records
        by_name = (await client.get("/v1/search", params={"q": "search a"}, headers=emp.mfa_headers)).json()
        assert by_name["staff"]["orgs"]["items"][0]["title"] == "Search A"
        assert (await client.get("/v1/search", params={"q": "northwind"}, headers=emp.headers)).json()["staff"] is None
    finally:
        await cli.revoke(emp.email)
