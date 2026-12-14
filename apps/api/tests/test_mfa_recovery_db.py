"""Two-factor recovery codes (lost phone), against real PostgreSQL.

The Supabase admin call that removes factors is replaced by a stand-in that deletes from the
stand-in auth.mfa_factors table (see test_mfa_db.py); the real call is exercised by the browser
tests against local Supabase.
"""

import re
from uuid import UUID

import asyncpg
import pytest

from c2c_api import cli
from c2c_api.core import supabase_admin
from tests.conftest import TestUser
from tests.test_mfa_db import _add_factor

pytestmark = pytest.mark.db

CODE = re.compile(r"^[A-Z2-7]{4}-[A-Z2-7]{4}-[A-Z2-7]{4}-[A-Z2-7]{4}$")


@pytest.fixture
def fake_supabase(admin_conn, monkeypatch):  # type: ignore[no-untyped-def]
    calls: list[UUID] = []

    async def remove(user_id: UUID, **_: object) -> int:
        calls.append(user_id)
        status = await admin_conn.execute("DELETE FROM auth.mfa_factors WHERE user_id = $1", user_id)
        return int(status.split()[-1])

    monkeypatch.setattr(supabase_admin, "remove_mfa_factors", remove)
    return calls


async def _person_with_mfa(client, admin_conn: asyncpg.Connection, label: str) -> TestUser:  # type: ignore[no-untyped-def]
    u = TestUser(label)
    assert (await client.get("/v1/me", headers=u.headers)).status_code == 200  # signs in once
    await _add_factor(admin_conn, u)
    return u


async def _codes(client, u: TestUser) -> list[str]:  # type: ignore[no-untyped-def]
    r = await client.post("/v1/me/mfa/recovery-codes", headers=u.mfa_headers)
    assert r.status_code == 200, r.text
    return r.json()["codes"]


async def test_codes_need_two_factor_on_and_a_two_factor_session(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    plain = TestUser("codes-plain")
    r = await client.post("/v1/me/mfa/recovery-codes", headers=plain.mfa_headers)
    assert r.status_code == 409  # two-factor not switched on

    u = await _person_with_mfa(client, admin_conn, "codes-ok")
    r = await client.post("/v1/me/mfa/recovery-codes", headers=u.headers)
    assert r.json()["error"]["code"] == "mfa_required"  # password-only session

    codes = await _codes(client, u)
    assert len(codes) == 10 and len(set(codes)) == 10
    assert all(CODE.match(c) for c in codes)
    status = (await client.get("/v1/me/mfa/recovery-codes", headers=u.mfa_headers)).json()
    assert status["remaining"] == 10


async def test_only_hashes_are_stored(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    u = await _person_with_mfa(client, admin_conn, "codes-hash")
    codes = await _codes(client, u)
    rows = await admin_conn.fetch("SELECT code_hash FROM c2c.mfa_recovery_codes WHERE user_id = $1", u.id)
    stored = b"".join(r["code_hash"] for r in rows)
    assert len(rows) == 10
    assert not any(c.replace("-", "").encode() in stored for c in codes)


async def test_a_code_switches_two_factor_off_once(client, admin_conn, fake_supabase) -> None:  # type: ignore[no-untyped-def]
    u = await _person_with_mfa(client, admin_conn, "recover")
    codes = await _codes(client, u)
    assert (await client.get("/v1/me", headers=u.headers)).status_code == 403  # locked to aal2

    # Typed loosely: lower case, spaces instead of dashes.
    r = await client.post("/v1/me/mfa/recover", json={"code": codes[3].lower().replace("-", " ")}, headers=u.headers)
    assert r.status_code == 200, r.text
    assert r.json()["factors_removed"] == 1
    assert fake_supabase == [u.id]

    assert (await client.get("/v1/me", headers=u.headers)).status_code == 200  # back in
    left = await admin_conn.fetchval("SELECT count(*) FROM c2c.mfa_recovery_codes WHERE user_id = $1", u.id)
    assert left == 0  # every remaining code is cancelled
    actions = await admin_conn.fetch("SELECT action FROM c2c.audit_logs WHERE actor_user_id = $1", u.id)
    assert "mfa.recovery_used" in {a["action"] for a in actions}

    r = await client.post("/v1/me/mfa/recover", json={"code": codes[3]}, headers=u.headers)
    assert r.status_code == 400


async def test_wrong_or_someone_elses_code_is_refused(client, admin_conn, fake_supabase) -> None:  # type: ignore[no-untyped-def]
    alice = await _person_with_mfa(client, admin_conn, "rec-alice")
    bob = await _person_with_mfa(client, admin_conn, "rec-bob")
    alice_codes = await _codes(client, alice)

    for code in ("AAAA-BBBB-CCCC-DDDD", alice_codes[0]):
        r = await client.post("/v1/me/mfa/recover", json={"code": code}, headers=bob.headers)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "invalid_recovery_code"
    assert fake_supabase == []
    failed = await admin_conn.fetchval(
        "SELECT count(*) FROM c2c.audit_logs WHERE actor_user_id = $1 AND action = 'mfa.recovery_failed'", bob.id
    )
    assert failed == 2
    assert (await client.get("/v1/me", headers=bob.headers)).status_code == 403  # still locked


async def test_code_is_not_used_up_if_the_sign_in_service_is_down(client, admin_conn, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    u = await _person_with_mfa(client, admin_conn, "rec-down")
    codes = await _codes(client, u)

    async def down(user_id: UUID, **_: object) -> int:
        raise supabase_admin.AuthAdminUnavailable("down")

    monkeypatch.setattr(supabase_admin, "remove_mfa_factors", down)
    r = await client.post("/v1/me/mfa/recover", json={"code": codes[0]}, headers=u.headers)
    assert r.status_code == 503
    unused = await admin_conn.fetchval(
        "SELECT count(*) FROM c2c.mfa_recovery_codes WHERE user_id = $1 AND used_at IS NULL", u.id
    )
    assert unused == 10


async def test_switching_off_deletes_the_codes(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    u = await _person_with_mfa(client, admin_conn, "rec-off")
    await _codes(client, u)
    # Password-only session cannot clear them while two-factor is on.
    assert (await client.delete("/v1/me/mfa/recovery-codes", headers=u.headers)).status_code == 403
    assert (await client.delete("/v1/me/mfa/recovery-codes", headers=u.mfa_headers)).status_code == 204
    assert await admin_conn.fetchval("SELECT count(*) FROM c2c.mfa_recovery_codes WHERE user_id = $1", u.id) == 0


async def test_new_codes_replace_old_ones(client, admin_conn, fake_supabase) -> None:  # type: ignore[no-untyped-def]
    u = await _person_with_mfa(client, admin_conn, "rec-new")
    old = await _codes(client, u)
    await _codes(client, u)
    r = await client.post("/v1/me/mfa/recover", json={"code": old[0]}, headers=u.headers)
    assert r.status_code == 400


async def test_operator_reset_needs_a_reason_and_is_audited(
    client, database, admin_conn, fake_supabase, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    u = await _person_with_mfa(client, admin_conn, "rec-op")
    await _codes(client, u)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", database["owner_url"])

    with pytest.raises(SystemExit):
        await cli.reset_mfa(u.email, "ok")
    assert "reset" in await cli.reset_mfa(u.email, "Video call, photo ID checked, ticket 42")

    assert (await client.get("/v1/me", headers=u.headers)).status_code == 200
    row = await admin_conn.fetchrow(
        "SELECT metadata FROM c2c.audit_logs WHERE target_id = $1 AND action = 'mfa.reset_by_operator'", str(u.id)
    )
    assert row is not None and "ticket 42" in row["metadata"]
    assert await admin_conn.fetchval("SELECT count(*) FROM c2c.mfa_recovery_codes WHERE user_id = $1", u.id) == 0
