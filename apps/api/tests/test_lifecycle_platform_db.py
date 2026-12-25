"""Organisation rename / soft delete and platform (staff) access, against real PostgreSQL."""

import asyncpg
import pytest

from c2c_api import cli
from tests.conftest import TestUser
from tests.test_tenancy_db import _create_org, _invite_and_join

pytestmark = pytest.mark.db


async def _ctx(conn: asyncpg.Connection, user: TestUser, org_id: str) -> None:
    await conn.execute("SELECT set_config('app.current_user_id', $1, false)", str(user.id))
    await conn.execute("SELECT set_config('app.current_org_id', $1, false)", org_id)


# ---------------- rename ----------------


async def test_owner_can_rename_and_it_is_audited(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("ren")
    org = await _create_org(client, owner, "Old Name Ltd")
    r = await client.patch(f"/v1/orgs/{org['id']}", json={"name": "New Name Ltd"}, headers=owner.headers)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "New Name Ltd"
    assert r.json()["slug"] == org["slug"]  # slug is stable
    meta = await admin_conn.fetchval(
        "SELECT metadata FROM c2c.audit_logs WHERE org_id = $1 AND action = 'org.renamed'", org["id"]
    )
    assert '"to": "New Name Ltd"' in meta


async def test_employee_cannot_rename(client) -> None:  # type: ignore[no-untyped-def]
    owner, emp = TestUser("ren-o"), TestUser("ren-e")
    org = await _create_org(client, owner)
    await _invite_and_join(client, owner, org["id"], emp, "standard_employee")
    r = await client.patch(f"/v1/orgs/{org['id']}", json={"name": "Hijacked"}, headers=emp.headers)
    assert r.status_code == 403


async def test_db_trigger_separates_update_and_delete(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    """org_admin holds org.update but not org.delete: the RLS policy lets the UPDATE through,
    the trigger must still refuse the soft delete. Also slug/created_by are immutable."""
    owner, admin = TestUser("trg-o"), TestUser("trg-a")
    org = await _create_org(client, owner)
    await _invite_and_join(client, owner, org["id"], admin, "org_admin")
    await _ctx(app_conn, admin, org["id"])
    with pytest.raises(asyncpg.InsufficientPrivilegeError, match="org_delete_denied"):
        await app_conn.execute("UPDATE c2c.organizations SET deleted_at = now() WHERE id = $1", org["id"])
    with pytest.raises(asyncpg.InsufficientPrivilegeError, match="immutable_column"):
        await app_conn.execute("UPDATE c2c.organizations SET slug = 'taken' WHERE id = $1", org["id"])
    # rename is allowed for org_admin
    assert (
        await app_conn.execute("UPDATE c2c.organizations SET name = 'Fine Ltd' WHERE id = $1", org["id"]) == "UPDATE 1"
    )


# ---------------- soft delete ----------------


async def test_delete_requires_confirmation_and_permission(client) -> None:  # type: ignore[no-untyped-def]
    owner, admin = TestUser("del-o"), TestUser("del-a")
    org = await _create_org(client, owner, "Delete Me Ltd")
    await _invite_and_join(client, owner, org["id"], admin, "org_admin")

    r = await client.request(
        "DELETE", f"/v1/orgs/{org['id']}", json={"confirm_name": "Delete Me Ltd"}, headers=admin.mfa_headers
    )
    assert r.status_code == 403  # org_admin lacks org.delete

    r = await client.request(
        "DELETE", f"/v1/orgs/{org['id']}", json={"confirm_name": "wrong"}, headers=owner.mfa_headers
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "confirmation_mismatch"


async def test_deleted_org_disappears_for_every_member(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner, emp = TestUser("gone-o"), TestUser("gone-e")
    org = await _create_org(client, owner, "Gone Ltd")
    await _invite_and_join(client, owner, org["id"], emp, "standard_employee")

    r = await client.request(
        "DELETE", f"/v1/orgs/{org['id']}", json={"confirm_name": "Gone Ltd"}, headers=owner.mfa_headers
    )
    assert r.status_code == 204, r.text

    for u in (owner, emp):
        assert (await client.get(f"/v1/orgs/{org['id']}", headers=u.headers)).status_code == 404
        assert (await client.get(f"/v1/orgs/{org['id']}/members", headers=u.headers)).status_code == 404
        me = (await client.get("/v1/me", headers=u.headers)).json()
        assert org["id"] not in [m["org_id"] for m in me["memberships"]]
    # data retained (soft delete), and the deletion audited
    assert await admin_conn.fetchval("SELECT deleted_at IS NOT NULL FROM c2c.organizations WHERE id = $1", org["id"])
    assert (
        await admin_conn.fetchval(
            "SELECT count(*) FROM c2c.audit_logs WHERE org_id = $1 AND action = 'org.deleted'", org["id"]
        )
        == 1
    )


# ---------------- platform staff ----------------


async def test_customers_cannot_use_platform_directory(client) -> None:  # type: ignore[no-untyped-def]
    u = TestUser("cust")
    await _create_org(client, u)
    r = await client.get("/v1/platform/orgs", headers=u.headers)
    assert r.status_code == 403
    me = (await client.get("/v1/me", headers=u.headers)).json()
    assert me["platform_role"] is None and me["platform_permissions"] == []


async def test_platform_roles_cannot_be_self_granted_through_api_role(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    u = TestUser("sneaky")
    await client.get("/v1/me", headers=u.headers)
    await app_conn.execute("SELECT set_config('app.current_user_id', $1, false)", str(u.id))
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app_conn.execute(
            "INSERT INTO c2c.platform_role_assignments (user_id, role_id) "
            "SELECT $1, id FROM c2c.roles WHERE key = 'platform_owner'",
            u.id,
        )


async def test_cli_grant_gives_metadata_directory_but_no_tenant_data(client, database, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    customer, staff = TestUser("tenant"), TestUser("staff")
    org = await _create_org(client, customer, "Private Books Ltd")
    await client.get("/v1/me", headers=staff.headers)  # staff signs in once

    monkeypatch.setenv("MIGRATION_DATABASE_URL", database["owner_url"])
    assert "Granted" in await cli.grant(staff.email, "internal_employee")

    me = (await client.get("/v1/me", headers=staff.headers)).json()
    assert me["platform_role"] == "internal_employee"
    assert "platform.financials.read" not in me["platform_permissions"]

    r = await client.get("/v1/platform/orgs", headers=staff.mfa_headers)
    assert r.status_code == 200, r.text
    entry = next(e for e in r.json() if e["id"] == org["id"])
    # Metadata and credit numbers only (0013), never the organisation's content.
    assert set(entry) == {
        "id",
        "name",
        "slug",
        "created_at",
        "deleted_at",
        "member_count",
        "credits_balance",
        "credits_reserved",
        "plan_name",
        "plan_credits",
        "plan_next_credits_at",
        "plan_features",  # the plan terms C2C agreed, like its name (E8-6)
        "ai_calls_30d",
        "ai_units_30d",
    }
    assert entry["member_count"] == 1 and entry["credits_balance"] == 5

    # ...but staff are not members, so the tenant's own endpoints still say 404
    assert (await client.get(f"/v1/orgs/{org['id']}/members", headers=staff.headers)).status_code == 404

    actions = [
        r["action"]
        for r in await admin_conn.fetch(
            "SELECT action FROM c2c.audit_logs WHERE target_id = $1 OR actor_user_id = $1::uuid ORDER BY id",
            str(staff.id),
        )
    ]
    assert actions[:2] == ["platform.role_granted", "platform.orgs.listed"]

    assert "Revoked" in await cli.revoke(staff.email)
    assert (await client.get("/v1/platform/orgs", headers=staff.mfa_headers)).status_code == 403


async def test_staff_activity_log_shows_staff_events_only(client, database, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    customer, admin, employee = TestUser("log-cust"), TestUser("log-admin"), TestUser("log-emp")
    org = await _create_org(client, customer, "Secret Activity Ltd")
    await client.patch(f"/v1/orgs/{org['id']}", json={"name": "Renamed Secret Ltd"}, headers=customer.headers)
    for u in (admin, employee):
        await client.get("/v1/me", headers=u.headers)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", database["owner_url"])
    await cli.grant(admin.email, "platform_admin")
    await cli.grant(employee.email, "internal_employee")
    try:
        # internal employees lack platform.audit.read
        assert (await client.get("/v1/platform/audit", headers=employee.mfa_headers)).status_code == 403
        # and a password-only session is refused even for an admin
        r = await client.get("/v1/platform/audit", headers=admin.headers)
        assert r.json()["error"]["code"] == "mfa_required"

        r = await client.get("/v1/platform/audit", headers=admin.mfa_headers)
        assert r.status_code == 200, r.text
        entries = r.json()
        assert all(e["action"].startswith("platform.") for e in entries)
        assert not any("org." in e["action"] for e in entries)  # no customer activity
        assert "Renamed Secret Ltd" not in r.text and org["id"] not in r.text
        grant = next(
            e for e in entries if e["action"] == "platform.role_granted" and e["target_email"] == employee.email
        )
        assert grant["actor_email"] is None  # granted from the operator command line
        assert set(grant) == {"id", "created_at", "action", "actor_email", "target_type", "target_email", "metadata"}

        # viewing the log is itself recorded
        again = (await client.get("/v1/platform/audit", headers=admin.mfa_headers)).json()
        assert again[0]["action"] == "platform.audit.viewed" and again[0]["actor_email"] == admin.email
    finally:
        await cli.revoke(admin.email)
        await cli.revoke(employee.email)
