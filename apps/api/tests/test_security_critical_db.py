"""Spec Part 18 critical security scenarios that are not already covered elsewhere (E10-1).

Where each of the eight scenarios is tested is listed in docs/TESTING.md ("Part 18 critical tests").
This file adds:
  1. Customer A cannot reach Customer B's data through ANY company endpoint the API has, found from the
     app's own routes, so modules added later are swept automatically.
  7. A person removed from a company by its owner is locked out at once, with a still-valid sign-in.
  7. A person who signs out cannot keep using the sign-in token they had (it is valid for an hour).
"""

import re
import time
import uuid

import jwt
import pytest

from tests.conftest import TEST_JWT_SECRET, TEST_SUPABASE_URL, TestUser
from tests.test_business_db import _join, _org

pytestmark = pytest.mark.db

ORG_LIST = re.compile(r"^/v1/orgs/\{org_id\}/[a-z0-9/_-]+$")  # company endpoints with no other id in the path


def _company_list_endpoints(client) -> list[str]:  # type: ignore[no-untyped-def]
    spec = client._transport.app.openapi()
    paths = sorted(p for p, ops in spec["paths"].items() if "get" in ops and ORG_LIST.match(p))
    assert len(paths) >= 15, paths  # the sweep must actually find the modules
    return paths


async def test_customer_a_cannot_reach_customer_b_through_any_company_endpoint(client) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("sweep-a"), TestUser("sweep-b")
    org_a = await _org(client, a, "Sweep A")
    org_b = await _org(client, b, "Sweep B")  # b is a real, signed-in customer of another company
    client_id = (
        await client.post(f"/v1/orgs/{org_a}/clients", json={"name": "Secret client"}, headers=a.headers)
    ).json()["id"]
    project_id = (
        await client.post(
            f"/v1/orgs/{org_a}/projects", json={"name": "Secret project", "status": "active"}, headers=a.headers
        )
    ).json()["id"]

    endpoints = _company_list_endpoints(client)

    leaks, owner_broken = [], []
    for template in endpoints:
        path = template.replace("{org_id}", org_a)
        if (await client.get(path, headers=a.headers)).status_code >= 500:
            owner_broken.append(template)
        r = await client.get(path, headers=b.headers)
        if r.status_code != 404 or "Secret" in r.text:
            leaks.append((template, r.status_code))
    assert owner_broken == []
    assert leaks == [], "another company's member got an answer other than 404"

    # Single records: reading, changing and deleting all look like "does not exist".
    for kind, rid in (("clients", client_id), ("projects", project_id)):
        url = f"/v1/orgs/{org_a}/{kind}/{rid}"
        assert (await client.get(url, headers=b.headers)).status_code == 404
        assert (await client.patch(url, json={"name": "Taken"}, headers=b.headers)).status_code == 404
        assert (await client.delete(url, headers=b.headers)).status_code == 404
        assert (await client.get(url, headers=a.headers)).json()["name"].startswith("Secret")

    # Pointing B's own company URL at A's record id does not reach it either.
    assert (await client.get(f"/v1/orgs/{org_b}/clients/{client_id}", headers=b.headers)).status_code == 404
    assert (await client.get(f"/v1/orgs/{org_b}/projects/{project_id}", headers=b.headers)).status_code == 404


async def test_member_removed_by_owner_is_locked_out_at_once(client) -> None:  # type: ignore[no-untyped-def]
    owner, emp = TestUser("rm-owner"), TestUser("rm-emp")
    org = await _org(client, owner, "Removal Co")
    await _join(client, owner, org, emp, "standard_employee")
    await client.post(f"/v1/orgs/{org}/clients", json={"name": "Kept client"}, headers=owner.headers)
    assert (await client.get(f"/v1/orgs/{org}/clients", headers=emp.headers)).status_code == 200

    members = (await client.get(f"/v1/orgs/{org}/members", headers=owner.headers)).json()
    emp_member = next(m["id"] for m in members if m["email"] == emp.email)
    assert (await client.delete(f"/v1/orgs/{org}/members/{emp_member}", headers=owner.headers)).status_code == 204

    # Same signed-in token as before: every company endpoint now answers 404.
    for template in _company_list_endpoints(client):
        r = await client.get(template.replace("{org_id}", org), headers=emp.headers)
        assert r.status_code == 404, (template, r.status_code)
    assert (await client.get(f"/v1/orgs/{org}", headers=emp.headers)).status_code == 404
    r = await client.post(f"/v1/orgs/{org}/clients", json={"name": "Sneaky"}, headers=emp.headers)
    assert r.status_code == 404


async def _add_session(conn, user: TestUser, *, not_after: str | None = None) -> uuid.UUID:  # type: ignore[no-untyped-def]
    """Stand-in for Supabase's auth.sessions (test databases have no auth schema)."""
    await conn.execute(
        "CREATE SCHEMA IF NOT EXISTS auth; "
        "CREATE TABLE IF NOT EXISTS auth.sessions (id uuid PRIMARY KEY, user_id uuid NOT NULL, not_after timestamptz)"
    )
    sid = uuid.uuid4()
    await conn.execute(
        "INSERT INTO auth.sessions (id, user_id, not_after) VALUES ($1, $2, $3::text::timestamptz)",
        sid,
        user.id,
        not_after,
    )
    return sid


def _session_headers(user: TestUser, sid: uuid.UUID) -> dict[str, str]:
    claims = {
        "sub": str(user.id),
        "email": user.email,
        "aud": "authenticated",
        "iss": f"{TEST_SUPABASE_URL}/auth/v1",
        "exp": int(time.time()) + 3600,
        "aal": "aal1",
        "session_id": str(sid),
    }
    return {"Authorization": f"Bearer {jwt.encode(claims, TEST_JWT_SECRET, algorithm='HS256')}"}


async def test_signed_out_token_is_refused_at_once(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    u = TestUser("signout")
    sid = await _add_session(admin_conn, u)
    headers = _session_headers(u, sid)
    r = await client.post("/v1/orgs", json={"name": "Signout Ltd"}, headers=headers)
    assert r.status_code == 201, r.text
    org_id = r.json()["id"]
    assert (await client.get(f"/v1/orgs/{org_id}/clients", headers=headers)).status_code == 200

    await admin_conn.execute("DELETE FROM auth.sessions WHERE id = $1", sid)  # what sign-out does

    for path in ("/v1/me", f"/v1/orgs/{org_id}", f"/v1/orgs/{org_id}/clients"):
        assert (await client.get(path, headers=headers)).status_code == 401, path
    r = await client.post(f"/v1/orgs/{org_id}/clients", json={"name": "After sign-out"}, headers=headers)
    assert r.status_code == 401


async def test_another_persons_session_or_an_expired_one_does_not_count(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    a, b = TestUser("sess-a"), TestUser("sess-b")
    a_sid = await _add_session(admin_conn, a)
    assert (await client.get("/v1/me", headers=_session_headers(a, a_sid))).status_code == 200
    assert (await client.get("/v1/me", headers=_session_headers(b, a_sid))).status_code == 401

    old = await _add_session(admin_conn, b, not_after="2000-01-01T00:00:00Z")
    assert (await client.get("/v1/me", headers=_session_headers(b, old))).status_code == 401
