"""Rate limiting. Redis-backed tests run when TEST_REDIS_URL points at a Redis (CI, or local Docker)."""

import os

import pytest
from redis.asyncio import Redis

from c2c_api.core import ratelimit
from c2c_api.core.errors import RateLimited
from tests.conftest import TestUser

REDIS_URL = os.environ.get("TEST_REDIS_URL")
needs_redis = pytest.mark.skipif(not REDIS_URL, reason="TEST_REDIS_URL not set")


async def test_unreachable_redis_fails_open(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """A limiter outage must not take the API down: the request is allowed (and logged)."""
    dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2, socket_timeout=0.2)
    monkeypatch.setattr(ratelimit, "get_redis", lambda: dead)
    await ratelimit.check(ratelimit.Limit("t", 1, 60), "someone")
    await ratelimit.check(ratelimit.Limit("t", 1, 60), "someone")  # would exceed if it were counting


async def test_disabled_without_redis(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(ratelimit, "get_redis", lambda: None)
    for _ in range(5):
        await ratelimit.check(ratelimit.Limit("t", 1, 60), "someone")


@needs_redis
async def test_counts_per_subject_and_reports_retry_after(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    r = Redis.from_url(REDIS_URL)  # type: ignore[arg-type]
    monkeypatch.setattr(ratelimit, "get_redis", lambda: r)
    limit = ratelimit.Limit(f"unit-{os.getpid()}", 3, 30)
    for _ in range(3):
        await ratelimit.check(limit, "alice")
    with pytest.raises(RateLimited) as exc:
        await ratelimit.check(limit, "alice")
    assert 1 <= exc.value.retry_after <= 30
    await ratelimit.check(limit, "bob")  # other users are unaffected
    await r.aclose()


@needs_redis
@pytest.mark.db
async def test_invitation_accept_is_throttled_per_user(client) -> None:  # type: ignore[no-untyped-def]
    """Guessing invitation tokens: after 10 attempts in 10 minutes the user gets 429."""
    guesser, bystander = TestUser("guess"), TestUser("bystander")
    bad = {"token": "x" * 43}
    for _ in range(ratelimit.INVITE_ACCEPT.limit):
        assert (await client.post("/v1/invitations/accept", json=bad, headers=guesser.headers)).status_code == 404
    r = await client.post("/v1/invitations/accept", json=bad, headers=guesser.headers)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert int(r.headers["retry-after"]) > 0
    # Someone else is not affected.
    assert (await client.post("/v1/invitations/accept", json=bad, headers=bystander.headers)).status_code == 404


@needs_redis
@pytest.mark.db
async def test_readiness_reports_redis(client) -> None:  # type: ignore[no-untyped-def]
    body = (await client.get("/health/ready")).json()
    assert body["checks"]["redis"] == "ok"
