"""Tenancy, RBAC and Row Level Security against a real PostgreSQL (spec Parts 8, 9, 18)."""

import uuid

import asyncpg
import pytest

from tests.conftest import APP_DB_USER, TestUser

pytestmark = pytest.mark.db


async def _create_org(client, user: TestUser, name: str = "Acme Trading") -> dict:  # type: ignore[no-untyped-def]
    r = await client.post("/v1/orgs", json={"name": name}, headers=user.headers)
    assert r.status_code == 201, r.text
    return r.json()


async def _invite_and_join(client, owner: TestUser, org_id: str, invitee: TestUser, role: str) -> str:  # type: ignore[no-untyped-def]
    r = await client.post(
        f"/v1/orgs/{org_id}/invitations", json={"email": invitee.email, "role": role}, headers=owner.headers
    )
    assert r.status_code == 201, r.text
    token = r.json()["accept_url"].rsplit("/", 1)[1]
    r = await client.post("/v1/invitations/accept", json={"token": token}, headers=invitee.headers)
    assert r.status_code == 200, r.text
    members = (await client.get(f"/v1/orgs/{org_id}/members", headers=owner.headers)).json()
    return next(m["id"] for m in members if m["email"] == invitee.email)


# ---------------- setup sanity ----------------


async def test_runtime_role_cannot_bypass_rls(admin_conn) -> None:  # type: ignore[no-untyped-def]
    row = await admin_conn.fetchrow("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = $1", APP_DB_USER)
    assert row["rolsuper"] is False
    assert row["rolbypassrls"] is False


async def test_readiness_reports_database_ok(client) -> None:  # type: ignore[no-untyped-def]
    r = await client.get("/health/ready")
    assert r.status_code == 200
    assert r.json()["checks"]["database"] == "ok"


async def test_seeded_roles_present(admin_conn) -> None:  # type: ignore[no-untyped-def]
    keys = {r["key"] for r in await admin_conn.fetch("SELECT key FROM c2c.roles")}
    assert len(keys) == 9
    assert {"platform_owner", "org_owner", "finance_manager", "read_only_viewer"} <= keys


# ---------------- registration and organisations ----------------


async def test_register_create_org_and_list(client) -> None:  # type: ignore[no-untyped-def]
    alice = TestUser("alice")
    me = (await client.get("/v1/me", headers=alice.headers)).json()
    assert me["email"] == alice.email
    assert me["memberships"] == []

    org = await _create_org(client, alice)
    assert org["role"] == "org_owner"

    me = (await client.get("/v1/me", headers=alice.headers)).json()
    assert [m["org_id"] for m in me["memberships"]] == [org["id"]]
    assert (await client.get(f"/v1/orgs/{org['id']}", headers=alice.headers)).status_code == 200


async def test_org_name_validation(client) -> None:  # type: ignore[no-untyped-def]
    u = TestUser("val")
    r = await client.post("/v1/orgs", json={"name": "x"}, headers=u.headers)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


# ---------------- cross-tenant isolation (critical, Part 18) ----------------


async def test_customer_a_cannot_access_customer_b_via_api(client) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("tenant-a"), TestUser("tenant-b")
    org_a = await _create_org(client, a, "Tenant A")
    org_b = await _create_org(client, b, "Tenant B")
    a_member = (await client.get(f"/v1/orgs/{org_a['id']}/members", headers=a.headers)).json()[0]["id"]

    for method, path, body in [
        ("GET", f"/v1/orgs/{org_a['id']}", None),
        ("GET", f"/v1/orgs/{org_a['id']}/members", None),
        ("POST", f"/v1/orgs/{org_a['id']}/invitations", {"email": b.email, "role": "org_owner"}),
        ("PATCH", f"/v1/orgs/{org_a['id']}/members/{a_member}", {"role": "read_only_viewer"}),
        ("DELETE", f"/v1/orgs/{org_a['id']}/members/{a_member}", None),
    ]:
        r = await client.request(method, path, json=body, headers=b.headers)
        assert r.status_code == 404, f"{method} {path} -> {r.status_code}"

    listed = [o["id"] for o in (await client.get("/v1/orgs", headers=b.headers)).json()]
    assert listed == [org_b["id"]]


async def test_unknown_org_and_foreign_org_look_identical(client) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("probe-a"), TestUser("probe-b")
    org_a = await _create_org(client, a)
    await client.get("/v1/me", headers=b.headers)
    foreign = await client.get(f"/v1/orgs/{org_a['id']}", headers=b.headers)
    missing = await client.get(f"/v1/orgs/{uuid.uuid4()}", headers=b.headers)
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json()["error"]["code"] == missing.json()["error"]["code"]


async def test_rls_blocks_cross_tenant_reads_in_sql(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    """Even if application code had a bug and set another tenant's org id, the database
    returns nothing for a non-member."""
    a, b = TestUser("sql-a"), TestUser("sql-b")
    org_a = await _create_org(client, a, "SQL Tenant A")
    await _create_org(client, b, "SQL Tenant B")

    async with app_conn.transaction():
        await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(b.id))
        await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", org_a["id"])
        orgs = await app_conn.fetch("SELECT id FROM c2c.organizations WHERE id = $1", uuid.UUID(org_a["id"]))
        members = await app_conn.fetch(
            "SELECT id FROM c2c.organization_members WHERE org_id = $1", uuid.UUID(org_a["id"])
        )
        audit = await app_conn.fetch("SELECT id FROM c2c.audit_logs WHERE org_id = $1", uuid.UUID(org_a["id"]))
        users = await app_conn.fetch("SELECT id FROM c2c.users WHERE id = $1", a.id)
    assert orgs == [] and members == [] and audit == [] and users == []


async def test_rls_blocks_self_insertion_into_foreign_org(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("ins-a"), TestUser("ins-b")
    org_a = await _create_org(client, a)
    await client.get("/v1/me", headers=b.headers)
    owner_role = await app_conn.fetchval("SELECT id FROM c2c.roles WHERE key = 'org_owner'")
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        async with app_conn.transaction():
            await app_conn.execute("SELECT set_config('app.current_user_id', $1, true)", str(b.id))
            await app_conn.execute("SELECT set_config('app.current_org_id', $1, true)", org_a["id"])
            await app_conn.execute(
                "INSERT INTO c2c.organization_members (id, org_id, user_id, role_id) VALUES ($1, $2, $3, $4)",
                uuid.uuid4(),
                uuid.UUID(org_a["id"]),
                b.id,
                owner_role,
            )


async def test_no_context_means_no_rows(client, app_conn) -> None:  # type: ignore[no-untyped-def]
    a = TestUser("noctx")
    await _create_org(client, a)
    assert await app_conn.fetch("SELECT id FROM c2c.organizations") == []
    assert await app_conn.fetch("SELECT id FROM c2c.organization_members") == []
    assert await app_conn.fetch("SELECT id FROM c2c.users") == []


# ---------------- invitations ----------------


async def test_invitation_flow_and_single_use(client) -> None:  # type: ignore[no-untyped-def]
    owner, invitee, stranger = TestUser("owner"), TestUser("invitee"), TestUser("stranger")
    org = await _create_org(client, owner)
    r = await client.post(
        f"/v1/orgs/{org['id']}/invitations",
        json={"email": invitee.email, "role": "standard_employee"},
        headers=owner.headers,
    )
    assert r.status_code == 201
    assert r.json()["delivery"] == "manual"  # email delivery is honestly reported as not integrated
    token = r.json()["accept_url"].rsplit("/", 1)[1]

    # Someone else holding the link cannot use it: the email must match the signed-in user.
    r = await client.post("/v1/invitations/accept", json={"token": token}, headers=stranger.headers)
    assert r.status_code == 404

    r = await client.post("/v1/invitations/accept", json={"token": token}, headers=invitee.headers)
    assert r.status_code == 200 and r.json()["role"] == "standard_employee"

    r = await client.post("/v1/invitations/accept", json={"token": token}, headers=invitee.headers)
    assert r.status_code == 404  # single use


async def test_revoked_invitation_cannot_be_accepted(client) -> None:  # type: ignore[no-untyped-def]
    owner, invitee = TestUser("rv-owner"), TestUser("rv-invitee")
    org = await _create_org(client, owner)
    r = await client.post(
        f"/v1/orgs/{org['id']}/invitations",
        json={"email": invitee.email, "role": "read_only_viewer"},
        headers=owner.headers,
    )
    inv_id, token = r.json()["id"], r.json()["accept_url"].rsplit("/", 1)[1]
    assert (await client.delete(f"/v1/orgs/{org['id']}/invitations/{inv_id}", headers=owner.headers)).status_code == 204
    r = await client.post("/v1/invitations/accept", json={"token": token}, headers=invitee.headers)
    assert r.status_code == 404


async def test_expired_invitation_cannot_be_accepted(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    owner, invitee = TestUser("ex-owner"), TestUser("ex-invitee")
    org = await _create_org(client, owner)
    r = await client.post(
        f"/v1/orgs/{org['id']}/invitations",
        json={"email": invitee.email, "role": "read_only_viewer"},
        headers=owner.headers,
    )
    token = r.json()["accept_url"].rsplit("/", 1)[1]
    await admin_conn.execute(
        "UPDATE c2c.invitations SET expires_at = now() - interval '1 minute' WHERE id = $1", uuid.UUID(r.json()["id"])
    )
    r = await client.post("/v1/invitations/accept", json={"token": token}, headers=invitee.headers)
    assert r.status_code == 404


async def test_invitation_rejects_platform_and_unknown_roles(client) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("pr-owner")
    org = await _create_org(client, owner)
    for role in ["platform_owner", "superuser"]:
        r = await client.post(
            f"/v1/orgs/{org['id']}/invitations", json={"email": "x@example.com", "role": role}, headers=owner.headers
        )
        assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_role"


# ---------------- permissions ----------------


async def test_viewer_cannot_invite_or_manage(client) -> None:  # type: ignore[no-untyped-def]
    owner, viewer = TestUser("pv-owner"), TestUser("pv-viewer")
    org = await _create_org(client, owner)
    viewer_member = await _invite_and_join(client, owner, org["id"], viewer, "read_only_viewer")

    r = await client.post(
        f"/v1/orgs/{org['id']}/invitations",
        json={"email": "y@example.com", "role": "read_only_viewer"},
        headers=viewer.headers,
    )
    assert r.status_code == 403
    r = await client.patch(
        f"/v1/orgs/{org['id']}/members/{viewer_member}", json={"role": "org_owner"}, headers=viewer.headers
    )
    assert r.status_code == 403
    assert (await client.get(f"/v1/orgs/{org['id']}/members", headers=viewer.headers)).status_code == 200


async def test_admin_cannot_escalate_to_owner(client) -> None:  # type: ignore[no-untyped-def]
    owner, admin, emp = TestUser("es-owner"), TestUser("es-admin"), TestUser("es-emp")
    org = await _create_org(client, owner)
    admin_member = await _invite_and_join(client, owner, org["id"], admin, "org_admin")
    emp_member = await _invite_and_join(client, owner, org["id"], emp, "standard_employee")

    for member in (admin_member, emp_member):
        r = await client.patch(
            f"/v1/orgs/{org['id']}/members/{member}", json={"role": "org_owner"}, headers=admin.headers
        )
        assert r.status_code == 403
    r = await client.post(
        f"/v1/orgs/{org['id']}/invitations",
        json={"email": "z@example.com", "role": "org_owner"},
        headers=admin.headers,
    )
    assert r.status_code == 403
    # Within their own permissions, admins can manage roles.
    r = await client.patch(
        f"/v1/orgs/{org['id']}/members/{emp_member}", json={"role": "department_manager"}, headers=admin.headers
    )
    assert r.status_code == 200 and r.json()["role"] == "department_manager"


async def test_last_owner_cannot_leave_or_be_demoted(client) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("lo-owner")
    org = await _create_org(client, owner)
    member_id = (await client.get(f"/v1/orgs/{org['id']}/members", headers=owner.headers)).json()[0]["id"]
    r = await client.delete(f"/v1/orgs/{org['id']}/members/{member_id}", headers=owner.headers)
    assert r.status_code == 409
    r = await client.patch(
        f"/v1/orgs/{org['id']}/members/{member_id}", json={"role": "org_admin"}, headers=owner.headers
    )
    assert r.status_code == 409


async def test_member_can_leave_and_then_loses_access(client) -> None:  # type: ignore[no-untyped-def]
    owner, emp = TestUser("lv-owner"), TestUser("lv-emp")
    org = await _create_org(client, owner)
    emp_member = await _invite_and_join(client, owner, org["id"], emp, "standard_employee")
    assert (await client.delete(f"/v1/orgs/{org['id']}/members/{emp_member}", headers=emp.headers)).status_code == 204
    assert (await client.get(f"/v1/orgs/{org['id']}", headers=emp.headers)).status_code == 404


# ---------------- audit ----------------


async def test_audit_trail_written_and_append_only(client, admin_conn, app_conn) -> None:  # type: ignore[no-untyped-def]
    owner, emp = TestUser("au-owner"), TestUser("au-emp")
    org = await _create_org(client, owner)
    member = await _invite_and_join(client, owner, org["id"], emp, "standard_employee")
    await client.patch(
        f"/v1/orgs/{org['id']}/members/{member}", json={"role": "read_only_viewer"}, headers=owner.headers
    )

    actions = [
        r["action"]
        for r in await admin_conn.fetch(
            "SELECT action FROM c2c.audit_logs WHERE org_id = $1 ORDER BY id", uuid.UUID(org["id"])
        )
    ]
    assert actions == ["org.created", "invitation.created", "invitation.accepted", "member.role_changed"]

    for stmt in ("UPDATE c2c.audit_logs SET action = 'tampered'", "DELETE FROM c2c.audit_logs"):
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app_conn.execute(stmt)


async def test_supabase_api_roles_have_no_access_if_present(admin_conn) -> None:  # type: ignore[no-untyped-def]
    for role in ("anon", "authenticated"):
        exists = await admin_conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role)
        if exists:
            assert not await admin_conn.fetchval("SELECT has_schema_privilege($1, 'c2c', 'USAGE')", role)
