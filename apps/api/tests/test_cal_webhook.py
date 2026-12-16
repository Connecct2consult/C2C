"""Cal booking webhook (E3-7): signed Cal bookings become website enquiries. Synthetic data only."""

import hashlib
import hmac
import json

import pytest
from pydantic import SecretStr

from c2c_api.modules.website import cal

SECRET = "synthetic-test-secret"


def _booking(**over: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "type": "consultation",
        "title": "Consultation between Connect2Consult and Synthetic Booker",
        "startTime": "2026-12-18T05:00:00Z",
        "endTime": "2026-12-18T05:15:00Z",
        "uid": "synthetic-uid-1",
        "additionalNotes": "We want to discuss monthly management accounts.",
        "attendees": [{"name": "Synthetic Booker", "email": "booker@example.com", "timeZone": "Asia/Karachi"}],
        "responses": {"name": {"value": "Synthetic Booker"}, "email": {"value": "booker@example.com"}},
    }
    payload.update(over)
    return payload


def _signed(event: dict[str, object], secret: str = SECRET) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(event).encode()
    sig = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return raw, {cal.SIGNATURE_HEADER: sig, "Content-Type": "application/json"}


# ---------- pure helpers (no database) ----------


def test_signature_check() -> None:
    raw, headers = _signed({"a": 1})
    assert cal.signature_is_valid(SECRET, raw, headers[cal.SIGNATURE_HEADER])
    assert cal.signature_is_valid(SECRET, raw, headers[cal.SIGNATURE_HEADER].upper())
    assert not cal.signature_is_valid(SECRET, raw + b" ", headers[cal.SIGNATURE_HEADER])
    assert not cal.signature_is_valid("other-secret", raw, headers[cal.SIGNATURE_HEADER])
    assert not cal.signature_is_valid(SECRET, raw, None)
    assert not cal.signature_is_valid(SECRET, raw, "no-secret-provided")  # Cal's value when no secret is set
    assert not cal.signature_is_valid("", raw, headers[cal.SIGNATURE_HEADER])


def test_booking_maps_to_a_consultation_enquiry() -> None:
    e = cal.booking_to_enquiry(_booking())
    assert e["kind"] == "consultation" and e["topic"] == "other" and e["consent"] is True
    assert e["name"] == "Synthetic Booker" and e["email"] == "booker@example.com"
    assert e["timezone"] == "Asia/Karachi"
    assert e["message"] == "We want to discuss monthly management accounts."
    assert e["preferred_times"] == "Booked in Cal: Fri 18 Dec 2026, 05:00 UTC (15 min), ref synthetic-uid-1"


def test_booking_mapping_tolerates_missing_or_odd_fields() -> None:
    e = cal.booking_to_enquiry(
        {"attendees": "nope", "responses": {"name": {"value": "Form Name"}, "email": "f@example.com"}}
    )
    assert e["name"] == "Form Name" and e["email"] == "f@example.com"
    assert e["preferred_times"] == "Booked in Cal" and e["timezone"] is None and e["message"] is None
    assert cal.booking_to_enquiry({})["name"] == ""


# ---------- route, against real PostgreSQL ----------


@pytest.fixture
def cal_secret(monkeypatch):  # type: ignore[no-untyped-def]
    from c2c_api.core import config

    monkeypatch.setattr(config.get_settings(), "cal_webhook_secret", SecretStr(SECRET))


@pytest.mark.db
async def test_signed_booking_is_stored_as_an_enquiry(client, admin_conn, cal_secret) -> None:  # type: ignore[no-untyped-def]
    raw, headers = _signed({"triggerEvent": "BOOKING_CREATED", "payload": _booking()})
    r = await client.post("/v1/public/cal-webhook", content=raw, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stored"] is True
    row = await admin_conn.fetchrow("SELECT * FROM c2c.website_enquiries WHERE id = $1", body["id"])
    assert row["kind"] == "consultation" and row["email"] == "booker@example.com" and row["status"] == "new"
    assert row["preferred_times"].startswith("Booked in Cal: Fri 18 Dec 2026, 05:00 UTC")


@pytest.mark.db
async def test_unsigned_or_tampered_deliveries_are_refused(client, admin_conn, cal_secret) -> None:  # type: ignore[no-untyped-def]
    event = {
        "triggerEvent": "BOOKING_CREATED",
        "payload": _booking(attendees=[{"name": "Forged", "email": "forged@example.com"}]),
    }
    raw, headers = _signed(event, secret="wrong-secret")
    assert (await client.post("/v1/public/cal-webhook", content=raw, headers=headers)).status_code == 401
    raw, _ = _signed(event)
    assert (
        await client.post("/v1/public/cal-webhook", content=raw, headers={"Content-Type": "application/json"})
    ).status_code == 401
    assert (
        await admin_conn.fetchval("SELECT count(*) FROM c2c.website_enquiries WHERE email = 'forged@example.com'") == 0
    )


@pytest.mark.db
async def test_other_events_are_acknowledged_but_not_stored(client, cal_secret) -> None:  # type: ignore[no-untyped-def]
    for trigger in ("PING", "BOOKING_CANCELLED", "BOOKING_RESCHEDULED"):
        raw, headers = _signed({"triggerEvent": trigger, "payload": _booking()})
        r = await client.post("/v1/public/cal-webhook", content=raw, headers=headers)
        assert r.status_code == 200 and r.json() == {"stored": False, "id": None}, r.text


@pytest.mark.db
async def test_bad_bookings_and_bodies_are_rejected(client, cal_secret) -> None:  # type: ignore[no-untyped-def]
    raw, headers = _signed(
        {"triggerEvent": "BOOKING_CREATED", "payload": _booking(attendees=[{"name": "No Email"}], responses={})}
    )
    r = await client.post("/v1/public/cal-webhook", content=raw, headers=headers)
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_booking"
    for bad in (b"not json", b"[1, 2]"):
        sig = hmac.new(SECRET.encode(), bad, hashlib.sha256).hexdigest()
        r = await client.post("/v1/public/cal-webhook", content=bad, headers={cal.SIGNATURE_HEADER: sig})
        assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_json"
    big = b"x" * (cal.MAX_BODY_BYTES + 1)
    r = await client.post("/v1/public/cal-webhook", content=big, headers={cal.SIGNATURE_HEADER: "x"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "payload_too_large"


@pytest.mark.db
async def test_endpoint_is_off_without_a_secret(client, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from c2c_api.core import config

    monkeypatch.setattr(config.get_settings(), "cal_webhook_secret", None)  # even if a local .env sets one
    raw, headers = _signed({"triggerEvent": "BOOKING_CREATED", "payload": _booking()})
    assert (await client.post("/v1/public/cal-webhook", content=raw, headers=headers)).status_code == 404
