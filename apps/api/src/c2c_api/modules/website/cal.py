"""Cal booking webhook (backlog E3-7): each booking made in the founder's Cal calendar is also stored
as a website enquiry (kind "consultation"), so staff see calendar bookings and form requests in one list.

Cal signs every delivery: header X-Cal-Signature-256 = hex HMAC-SHA256 of the raw body, keyed with the
secret set on the Cal webhook. The same secret lives in CAL_WEBHOOK_SECRET (environment only, never in
code). Without it the endpoint is switched off. Pure helpers here; the route is in router.py.
"""

import hashlib
import hmac
from datetime import UTC, datetime
from typing import Any

MAX_BODY_BYTES = 64 * 1024
SIGNATURE_HEADER = "X-Cal-Signature-256"
STORED_EVENTS = frozenset({"BOOKING_CREATED"})


def signature_is_valid(secret: str, body: bytes, signature: str | None) -> bool:
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


def _text(value: Any, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value[:limit] if value else None


def _response(payload: dict[str, Any], key: str) -> Any:
    """Cal booking-form answers look like {"notes": {"label": "...", "value": "..."}}."""
    responses = payload.get("responses")
    answer = responses.get(key) if isinstance(responses, dict) else None
    return answer.get("value") if isinstance(answer, dict) else answer


def _when(payload: dict[str, Any]) -> str | None:
    try:
        start = datetime.fromisoformat(str(payload["startTime"]).replace("Z", "+00:00")).astimezone(UTC)
        end = datetime.fromisoformat(str(payload["endTime"]).replace("Z", "+00:00")).astimezone(UTC)
    except (KeyError, ValueError):
        return None
    minutes = int((end - start).total_seconds() // 60)
    return f"{start:%a %d %b %Y, %H:%M} UTC ({minutes} min)"


def booking_to_enquiry(payload: dict[str, Any]) -> dict[str, Any]:
    """Map a Cal BOOKING_CREATED payload to the fields of an enquiry (validated by EnquiryIn)."""
    attendees = payload.get("attendees")
    first = attendees[0] if isinstance(attendees, list) and attendees else None
    attendee: dict[str, Any] = first if isinstance(first, dict) else {}
    when = _when(payload)
    uid = _text(payload.get("uid"), 64)
    booked = "Booked in Cal" + (f": {when}" if when else "") + (f", ref {uid}" if uid else "")
    return {
        "kind": "consultation",
        "name": _text(attendee.get("name") or _response(payload, "name"), 120) or "",
        "email": _text(attendee.get("email") or _response(payload, "email"), 254) or "",
        "company": None,
        "phone": _text(_response(payload, "attendeePhoneNumber"), 40),
        "topic": "other",
        "message": _text(payload.get("additionalNotes") or _response(payload, "notes"), 4000),
        "preferred_times": booked[:300],
        "timezone": _text(attendee.get("timeZone"), 80),
        "consent": True,
    }
