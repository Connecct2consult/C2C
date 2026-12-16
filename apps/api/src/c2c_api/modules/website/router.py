"""Public website endpoints (Phase 2): contact and consultation-booking enquiries.

POST /v1/public/enquiries needs no sign-in. It is protected by input validation, a Redis rate limit
per caller address, and a per-email flood guard inside the database function. POST
/v1/public/cal-webhook stores bookings from the founder's Cal calendar the same way, accepting only
deliveries signed with CAL_WEBHOOK_SECRET (see cal.py). Staff read enquiries
through GET /v1/platform/enquiries (platform.enquiries.read + two-factor sign-in), and every read is
audited.
"""

import json
import logging
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, EmailStr, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from c2c_api.core import audit, notify, ratelimit
from c2c_api.core.config import get_settings
from c2c_api.core.deps import Actor, get_actor, get_session, require_mfa
from c2c_api.core.errors import AppError, Forbidden, NotFound, RateLimited, Unauthorized
from c2c_api.modules.website import cal

log = logging.getLogger(__name__)

public_router = APIRouter(prefix="/v1/public", tags=["website"])
platform_router = APIRouter(prefix="/v1/platform", tags=["platform"])

# Per caller address (in production this is mostly the web server, so it acts as an overall cap).
ENQUIRY_SUBMIT = ratelimit.Limit("enquiry-submit", 30, 3600)
# Cal delivers from one address; this only caps abuse of the endpoint.
CAL_WEBHOOK = ratelimit.Limit("cal-webhook", 120, 3600)

Topic = Literal["advisory", "ai", "solutions", "pricing", "partnership", "other"]


class EnquiryIn(BaseModel):
    kind: Literal["contact", "consultation"]
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr = Field(max_length=254)
    company: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    topic: Topic
    message: str | None = Field(default=None, max_length=4000)
    preferred_times: str | None = Field(default=None, max_length=300)
    timezone: str | None = Field(default=None, max_length=80)
    consent: Literal[True]


class EnquiryCreated(BaseModel):
    id: UUID


@public_router.post("/enquiries", status_code=201, response_model=EnquiryCreated)
async def submit_enquiry(
    body: EnquiryIn, request: Request, session: AsyncSession = Depends(get_session)
) -> EnquiryCreated:
    await ratelimit.check(ENQUIRY_SUBMIT, request.client.host if request.client else "unknown")
    if body.kind == "contact" and (body.message is None or len(body.message.strip()) < 10):
        raise AppError("A message of at least 10 characters is required.", code="message_required")
    return EnquiryCreated(id=await _store(session, body))


async def _store(session: AsyncSession, body: EnquiryIn) -> UUID:
    try:
        new_id: UUID = (
            await session.execute(
                text(
                    "SELECT c2c.submit_website_enquiry(:kind, :name, :email, :company, :phone, :topic, "
                    ":message, :preferred_times, :timezone)"
                ),
                body.model_dump(exclude={"consent"}),
            )
        ).scalar_one()
    except DBAPIError as exc:
        if "enquiry_rate_limited" in str(exc.orig):
            raise RateLimited(retry_after=3600) from exc
        raise
    # Staff who read enquiries get an in-app notice with a link (no names or contact details).
    await notify.staff(session, "staff.enquiry", permission="platform.enquiries.read", entity_id=new_id)
    await session.commit()
    return new_id


class CalWebhookResult(BaseModel):
    stored: bool
    id: UUID | None = None


# Server-to-server (Cal -> API), not called by the web app, so it is left out of the OpenAPI schema.
@public_router.post("/cal-webhook", response_model=CalWebhookResult, include_in_schema=False)
async def cal_webhook(request: Request, session: AsyncSession = Depends(get_session)) -> CalWebhookResult:
    secret = get_settings().cal_webhook_secret
    if secret is None or not secret.get_secret_value():
        raise NotFound()
    await ratelimit.check(CAL_WEBHOOK, request.client.host if request.client else "unknown")
    raw = await request.body()
    if len(raw) > cal.MAX_BODY_BYTES:
        raise AppError("Payload too large.", code="payload_too_large")
    if not cal.signature_is_valid(secret.get_secret_value(), raw, request.headers.get(cal.SIGNATURE_HEADER)):
        raise Unauthorized("Invalid webhook signature.", code="invalid_signature")
    try:
        event = json.loads(raw)
    except ValueError as exc:
        raise AppError("Body is not valid JSON.", code="invalid_json") from exc
    if not isinstance(event, dict):
        raise AppError("Body is not a Cal webhook event.", code="invalid_json")
    payload = event.get("payload")
    if event.get("triggerEvent") not in cal.STORED_EVENTS or not isinstance(payload, dict):
        return CalWebhookResult(stored=False)  # pings, cancellations, reschedules: acknowledged, not stored
    try:
        enquiry = EnquiryIn(**cal.booking_to_enquiry(payload))
    except ValidationError as exc:
        raise AppError("The booking has no valid name or email.", code="invalid_booking") from exc
    try:
        new_id = await _store(session, enquiry)
    except RateLimited:
        # The booking itself is already made in Cal; only the copy in the enquiry list is skipped.
        log.warning("cal booking not copied to enquiries: per-email flood guard")
        return CalWebhookResult(stored=False)
    return CalWebhookResult(stored=True, id=new_id)


class EnquiryOut(BaseModel):
    id: UUID
    created_at: datetime
    kind: str
    status: str
    name: str
    email: str
    company: str | None
    phone: str | None
    topic: str
    message: str | None
    preferred_times: str | None
    timezone: str | None
    lead_id: UUID | None = None  # the sales lead this enquiry became, if any


@platform_router.get("/enquiries", response_model=list[EnquiryOut])
async def list_enquiries(actor: Actor = Depends(get_actor), limit: int = Query(100, ge=1, le=500)) -> list[EnquiryOut]:
    """Website enquiries for C2C staff, newest first."""
    require_mfa(actor)
    try:
        rows = (
            (await actor.session.execute(text("SELECT * FROM c2c.platform_website_enquiries(:n)"), {"n": limit}))
            .mappings()
            .all()
        )
    except DBAPIError as exc:
        if "platform_permission_denied" in str(exc.orig):
            raise Forbidden("Missing permission: platform.enquiries.read") from exc
        raise
    await audit.record(actor, "platform.enquiries.listed", metadata={"count": len(rows)})
    await actor.session.commit()
    return [EnquiryOut(**r) for r in rows]
