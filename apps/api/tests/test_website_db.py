"""Website enquiries (contact and consultation forms), against real PostgreSQL."""

import asyncpg
import pytest

from c2c_api import cli
from tests.conftest import TestUser

pytestmark = pytest.mark.db


def _enquiry(**over: object) -> dict[str, object]:
    body: dict[str, object] = {
        "kind": "contact",
        "name": "Synthetic Visitor",
        "email": "visitor@example.com",
        "company": "Example Trading LLC",
        "topic": "advisory",
        "message": "We would like help with monthly management accounts.",
        "consent": True,
    }
    body.update(over)
    return body


async def test_visitor_can_submit_without_signing_in(client, admin_conn) -> None:  # type: ignore[no-untyped-def]
    r = await client.post("/v1/public/enquiries", json=_enquiry(email="Contact.One@Example.com"))
    assert r.status_code == 201, r.text
    row = await admin_conn.fetchrow("SELECT * FROM c2c.website_enquiries WHERE id = $1", r.json()["id"])
    assert row["email"] == "contact.one@example.com"  # normalised
    assert row["status"] == "new" and row["kind"] == "contact"


async def test_booking_needs_no_message(client) -> None:  # type: ignore[no-untyped-def]
    r = await client.post(
        "/v1/public/enquiries",
        json=_enquiry(
            kind="consultation",
            email="book@example.com",
            message=None,
            preferred_times="Weekday mornings",
            timezone="GST",
        ),
    )
    assert r.status_code == 201, r.text


@pytest.mark.parametrize(
    ("over", "status"),
    [
        ({"consent": False}, 422),
        ({"topic": "crypto"}, 422),
        ({"email": "not-an-email"}, 422),
        ({"name": "A"}, 422),
        ({"message": "x" * 4001}, 422),
        ({"message": "short"}, 400),  # a contact message needs at least 10 characters
    ],
)
async def test_invalid_enquiries_are_rejected(client, over, status) -> None:  # type: ignore[no-untyped-def]
    r = await client.post("/v1/public/enquiries", json=_enquiry(**{"email": "invalid@example.com", **over}))
    assert r.status_code == status, r.text


async def test_flood_guard_per_email(client) -> None:  # type: ignore[no-untyped-def]
    for _ in range(5):
        assert (await client.post("/v1/public/enquiries", json=_enquiry(email="flood@example.com"))).status_code == 201
    r = await client.post("/v1/public/enquiries", json=_enquiry(email="flood@example.com"))
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"


async def test_runtime_role_cannot_read_table_directly(app_conn) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app_conn.fetch("SELECT * FROM c2c.website_enquiries")


async def test_only_staff_with_permission_and_mfa_can_list(client, database, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    await client.post("/v1/public/enquiries", json=_enquiry(email="listed@example.com"))
    customer, staff = TestUser("enq-cust"), TestUser("enq-staff")
    for u in (customer, staff):
        await client.get("/v1/me", headers=u.headers)

    assert (await client.get("/v1/platform/enquiries", headers=customer.mfa_headers)).status_code == 403

    monkeypatch.setenv("MIGRATION_DATABASE_URL", database["owner_url"])
    await cli.grant(staff.email, "internal_employee")
    try:
        r = await client.get("/v1/platform/enquiries", headers=staff.headers)
        assert r.json()["error"]["code"] == "mfa_required"
        r = await client.get("/v1/platform/enquiries", headers=staff.mfa_headers)
        assert r.status_code == 200, r.text
        assert any(e["email"] == "listed@example.com" for e in r.json())
    finally:
        await cli.revoke(staff.email)
