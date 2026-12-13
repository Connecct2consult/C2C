"""Two-factor sign-in (MFA) enforcement, against real PostgreSQL.

Supabase keeps factors in auth.mfa_factors. Test databases are fresh databases without Supabase's
auth schema, so a minimal stand-in table with the same columns the API reads is created here. The
real table is exercised by the browser tests against local Supabase.
"""

import uuid

import asyncpg
import pytest

from c2c_api import cli
from tests.conftest import TestUser
from tests.test_tenancy_db import _create_org

pytestmark = pytest.mark.db


async def _add_factor(conn: asyncpg.Connection, user: TestUser, status: str = "verified") -> None:
    await conn.execute(
        "CREATE SCHEMA IF NOT EXISTS auth; "
        "CREATE TABLE IF NOT EXISTS auth.mfa_factors "
        "(id uuid PRIMARY KEY, user_id uuid NOT NULL, factor_type text NOT NULL, status text NOT NULL)"
    )
    await conn.execute(
        "INSERT INTO auth.mfa_factors (id, user_id, factor_type, status) VALUES ($1, $2, 'totp', $3)",
        uuid.uuid4(),
        user.id,
        status,
    )


async def test_without_mfa_set_up_a_password_session_works(client) -> None:  # type: ignore[no-untyped-def]
    u = TestUser("nomfa")
    r = await client.get("/v1/me", headers=u.headers)
    assert r.status_code == 200
    assert r.json()["mfa_verified"] is False


async def test_once_mfa_is_on_a_password_only_session_is_refused(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    """A stolen password alone must not open the account of someone who switched MFA on."""
    u = TestUser("mfa-on")
    org = await _create_org(client, u)
    await _add_factor(admin_conn, u)

    for path in ("/v1/me", f"/v1/orgs/{org['id']}", f"/v1/orgs/{org['id']}/members"):
        r = await client.get(path, headers=u.headers)
        assert r.status_code == 403, path
        assert r.json()["error"]["code"] == "mfa_required"

    r = await client.get("/v1/me", headers=u.mfa_headers)
    assert r.status_code == 200
    assert r.json()["mfa_verified"] is True


async def test_unfinished_setup_does_not_lock_the_person_out(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    u = TestUser("mfa-half")
    await _add_factor(admin_conn, u, status="unverified")
    assert (await client.get("/v1/me", headers=u.headers)).status_code == 200


async def test_one_persons_mfa_does_not_affect_another(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("mfa-a"), TestUser("mfa-b")
    await _add_factor(admin_conn, a)
    assert (await client.get("/v1/me", headers=b.headers)).status_code == 200


async def test_the_check_only_answers_for_the_signed_in_person(app_conn) -> None:  # type: ignore[no-untyped-def]
    """The database helper takes no user id, so the API role cannot ask about other accounts."""
    with pytest.raises(asyncpg.UndefinedFunctionError):
        await app_conn.fetchval("SELECT c2c.current_user_has_mfa($1)", uuid.uuid4())
    assert await app_conn.fetchval("SELECT c2c.current_user_has_mfa()") is False  # no user in context


async def test_deleting_an_organisation_needs_a_two_factor_session(client) -> None:  # type: ignore[no-untyped-def]
    owner = TestUser("del-mfa")
    org = await _create_org(client, owner, "Careful Ltd")
    body = {"confirm_name": "Careful Ltd"}

    r = await client.request("DELETE", f"/v1/orgs/{org['id']}", json=body, headers=owner.headers)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "mfa_required"
    assert (await client.get(f"/v1/orgs/{org['id']}", headers=owner.headers)).status_code == 200  # still there

    r = await client.request("DELETE", f"/v1/orgs/{org['id']}", json=body, headers=owner.mfa_headers)
    assert r.status_code == 204, r.text


async def test_staff_tools_need_a_two_factor_session(client, database, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    staff = TestUser("staff-mfa")
    await client.get("/v1/me", headers=staff.headers)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", database["owner_url"])
    await cli.grant(staff.email, "platform_admin")
    try:
        r = await client.get("/v1/platform/orgs", headers=staff.headers)
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "mfa_required"
        assert (await client.get("/v1/platform/orgs", headers=staff.mfa_headers)).status_code == 200
    finally:
        await cli.revoke(staff.email)
