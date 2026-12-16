"""Time-limited support access and the admin directory, against real PostgreSQL: who can open and
end access, what support staff can read and only while access lasts, the client-visible log,
read-only enforcement in the database, and admin users/health access."""

import re

import asyncpg
import pytest

from c2c_api import cli
from tests.conftest import TestUser

pytestmark = pytest.mark.db
STAFF = "/v1/platform/support"


async def _staff(client, monkeypatch, database, label: str, role: str) -> TestUser:  # type: ignore[no-untyped-def]
    person = TestUser(label)
    await client.get("/v1/me", headers=person.headers)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", database["owner_url"])
    await cli.grant(person.email, role)
    return person


async def _org_with_records(client, owner: TestUser) -> str:  # type: ignore[no-untyped-def]
    r = await client.post("/v1/orgs", json={"name": "Support Co"}, headers=owner.headers)
    assert r.status_code == 201, r.text
    org = str(r.json()["id"])
    r = await client.post(f"/v1/orgs/{org}/clients", json={"name": "Acme Holdings"}, headers=owner.headers)
    assert r.status_code == 201, r.text
    r = await client.post(
        f"/v1/orgs/{org}/projects", json={"name": "Year-end close", "client_id": r.json()["id"]}, headers=owner.headers
    )
    assert r.status_code == 201, r.text
    return org


async def test_support_access_lifecycle(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("sup-owner")
    viewer = TestUser("sup-viewer")
    await client.get("/v1/me", headers=viewer.headers)
    org = await _org_with_records(client, owner)
    r = await client.post(
        f"/v1/orgs/{org}/invitations", json={"email": viewer.email, "role": "read_only_viewer"}, headers=owner.headers
    )
    token = r.json()["accept_url"].rsplit("/", 1)[1]
    assert (
        await client.post("/v1/invitations/accept", json={"token": token}, headers=viewer.headers)
    ).status_code == 200

    emp = await _staff(client, monkeypatch, database, "sup-emp", "internal_employee")
    try:
        h = emp.mfa_headers
        view = f"{STAFF}/orgs/{org}"
        # Before any grant: nothing to see.
        r = await client.get(view, headers=h)
        assert r.status_code == 404 and r.json()["error"]["code"] == "no_support_access"
        assert org not in [o["org_id"] for o in (await client.get(f"{STAFF}/orgs", headers=h)).json()]

        # Only owners/admins manage access; bad requests are refused.
        assert (await client.get(f"/v1/orgs/{org}/support", headers=viewer.headers)).status_code == 403
        for body in (
            {"reason": "Help", "hours": 2},
            {"reason": "Hi", "hours": 1},
            {"reason": "Fine reason", "hours": 999},
        ):
            assert (
                await client.post(f"/v1/orgs/{org}/support/grants", json=body, headers=owner.headers)
            ).status_code == 422
        r = await client.post(
            f"/v1/orgs/{org}/support/grants",
            json={"reason": "  Help importing our client list ", "hours": 8},
            headers=owner.headers,
        )
        assert r.status_code == 201, r.text
        grant = r.json()
        assert grant["active"] and grant["reason"] == "Help importing our client list"
        assert grant["created_by_name"] == owner.email

        # Staff: two-factor and the permission are required.
        assert (await client.get(view, headers=emp.headers)).json()["error"]["code"] == "mfa_required"
        assert (await client.get(view, headers=owner.mfa_headers)).status_code == 403  # a client is not staff

        listed = (await client.get(f"{STAFF}/orgs", headers=h)).json()
        mine = next(o for o in listed if o["org_id"] == org)
        assert mine["org_name"] == "Support Co" and mine["granted_by"] == owner.email

        r = await client.get(view, headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["counts"] == {"clients": 1, "projects": 1, "service_requests": 0, "deliverables": 0}
        assert [c["name"] for c in body["clients"]] == ["Acme Holdings"]
        r = await client.get(view, params={"kind": "projects", "q": "year"}, headers=h)
        assert [(p["name"], p["client_name"]) for p in r.json()["projects"]] == [("Year-end close", "Acme Holdings")]

        # Read-only: staff are not members, so every write route stays closed.
        assert (await client.post(f"/v1/orgs/{org}/clients", json={"name": "Nope Ltd"}, headers=h)).status_code == 404
        assert (await client.get(f"/v1/orgs/{org}/clients", headers=h)).status_code == 404

        # The owner sees every grant and every view.
        overview = (await client.get(f"/v1/orgs/{org}/support", headers=owner.headers)).json()
        actions = [(e["action"], e["kind"], e["actor"]) for e in overview["log"]]
        assert ("support.viewed", "projects", emp.email) in actions
        assert ("support.viewed", "clients", emp.email) in actions
        assert ("support.granted", None, owner.email) in actions
        assert next(e for e in overview["log"] if e["action"] == "support.granted")["hours"] == 8

        # Ending access closes it at once, and only once.
        r = await client.post(f"/v1/orgs/{org}/support/grants/{grant['id']}/end", headers=owner.headers)
        assert r.status_code == 200 and r.json()["active"] is False and r.json()["revoked_by_name"] == owner.email
        assert (await client.get(view, headers=h)).status_code == 404
        r = await client.post(f"/v1/orgs/{org}/support/grants/{grant['id']}/end", headers=owner.headers)
        assert r.status_code == 409 and r.json()["error"]["code"] == "support_access_ended"
        log = (await client.get(f"/v1/orgs/{org}/support", headers=owner.headers)).json()["log"]
        assert log[0]["action"] == "support.ended"
    finally:
        await cli.revoke(emp.email)


async def test_database_keeps_support_read_only_and_time_limited(client, monkeypatch, database, app_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("sup-db-owner")
    org = await _org_with_records(client, owner)
    emp = await _staff(client, monkeypatch, database, "sup-db-emp", "internal_employee")

    async def as_staff(sql: str, *args: object) -> list[asyncpg.Record]:
        async with app_conn.transaction():
            await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(emp.id))
            await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", org)
            return list(await app_conn.fetch(sql, *args))

    try:
        assert await as_staff("SELECT name FROM c2c.clients") == []  # no grant yet
        r = await client.post(
            f"/v1/orgs/{org}/support/grants", json={"reason": "Check a report", "hours": 1}, headers=owner.headers
        )
        grant_id = r.json()["id"]
        assert [r["name"] for r in await as_staff("SELECT name FROM c2c.clients")] == ["Acme Holdings"]
        # No writing, even with access open.
        assert await as_staff("UPDATE c2c.clients SET name = 'Changed' RETURNING id") == []
        assert await as_staff("DELETE FROM c2c.projects RETURNING id") == []
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await as_staff("INSERT INTO c2c.clients (org_id, name) VALUES ($1, 'Sneaky')", org)
        # Staff cannot see or change the grants themselves.
        assert await as_staff("SELECT id FROM c2c.support_grants") == []

        # A grant cannot be stretched, only ended; nor can it last more than 7 days.
        async with app_conn.transaction():
            await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(owner.id))
            await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", org)
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await app_conn.execute(
                    "UPDATE c2c.support_grants SET expires_at = expires_at + interval '1 day' WHERE id = $1", grant_id
                )
        async with app_conn.transaction():
            await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(owner.id))
            await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", org)
            with pytest.raises(asyncpg.CheckViolationError):
                await app_conn.execute(
                    "INSERT INTO c2c.support_grants (org_id, reason, created_by, expires_at) "
                    "VALUES ($1, 'Too long please', $2, now() + interval '8 days')",
                    org,
                    owner.id,
                )
    finally:
        await cli.revoke(emp.email)
    # Without the staff role the open grant no longer helps.
    assert await as_staff("SELECT name FROM c2c.clients") == []


async def test_admin_users_and_health(client, monkeypatch, database) -> None:  # type: ignore[no-untyped-def]
    emp = await _staff(client, monkeypatch, database, "adm-emp", "internal_employee")
    admin = await _staff(client, monkeypatch, database, "adm-admin", "platform_admin")
    try:
        for path in ("/v1/platform/admin/users", "/v1/platform/admin/health"):
            assert (await client.get(path, headers=emp.mfa_headers)).status_code == 403, path
            assert (await client.get(path, headers=admin.headers)).json()["error"]["code"] == "mfa_required"
        found = (
            await client.get("/v1/platform/admin/users", params={"q": admin.email.upper()}, headers=admin.mfa_headers)
        ).json()
        assert found["total"] == 1
        me = found["items"][0]
        assert me["email"] == admin.email and me["platform_role"] == "platform_admin" and me["org_count"] == 0
        staff = (
            await client.get(
                "/v1/platform/admin/users", params={"staff_only": "true", "limit": 200}, headers=admin.mfa_headers
            )
        ).json()
        assert all(u["platform_role"] for u in staff["items"])
        assert next(u for u in staff["items"] if u["email"] == emp.email)["platform_role"] == "internal_employee"
        one = (await client.get("/v1/platform/admin/users", params={"limit": 1}, headers=admin.mfa_headers)).json()
        assert len(one["items"]) == 1 and one["total"] >= 2
        health = (await client.get("/v1/platform/admin/health", headers=admin.mfa_headers)).json()
        assert health["checks"][0]["name"] == "database" and health["checks"][0]["status"] == "ok"
        assert re.fullmatch(r"\d{4}_\w+", health["schema_version"] or "")  # the latest migration
        assert health["users"] >= 2
        audit = (await client.get("/v1/platform/audit", headers=admin.mfa_headers)).json()
        assert any(a["action"] == "platform.users.listed" for a in audit)
    finally:
        await cli.revoke(emp.email)
        await cli.revoke(admin.email)
