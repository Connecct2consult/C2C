"""Fixed-window rate limiting in Redis (spec Part 18).

Requests reach the API through the Next.js server, so limits are keyed on the authenticated USER,
never on client IP (every visitor would share the web server's IP).

If Redis is unreachable the request is allowed and a warning is logged (fail-open): an outage of
the limiter must not take the whole product down. /health/ready reports Redis, so it is visible.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import lru_cache

import structlog
from fastapi import Depends
from redis.asyncio import Redis
from redis.exceptions import RedisError

from c2c_api.core.config import get_settings
from c2c_api.core.errors import RateLimited
from c2c_api.core.security import AuthenticatedUser, get_current_user

log = structlog.get_logger()

# INCR, set the window's expiry on the first hit, return (count, ms left). Atomic in Redis.
_SCRIPT = """
local c = redis.call('INCR', KEYS[1])
if c == 1 then redis.call('PEXPIRE', KEYS[1], ARGV[1]) end
return {c, redis.call('PTTL', KEYS[1])}
"""


@dataclass(frozen=True, slots=True)
class Limit:
    bucket: str
    limit: int
    window_seconds: int


# Every authenticated request, per user.
GLOBAL = Limit("all", 300, 60)
# Sensitive actions, per user.
ORG_CREATE = Limit("org-create", 10, 3600)
INVITE_CREATE = Limit("invite-create", 30, 3600)
INVITE_ACCEPT = Limit("invite-accept", 10, 600)
# Two-factor recovery: guessing codes must be hopeless, and new codes are rarely needed.
MFA_RECOVER = Limit("mfa-recover", 5, 900)
MFA_CODES_CREATE = Limit("mfa-codes", 10, 3600)
# AI tasks use the shared free AI allowance: keep one person from using it all.
AI_TASK_CREATE = Limit("ai-task", 20, 3600)
FILE_UPLOAD = Limit("file-upload", 60, 3600)
FILE_SEARCH = Limit("file-search", 60, 3600)  # each search may ask Cloudflare and start a fill


@lru_cache
def get_redis() -> Redis | None:
    url = get_settings().redis_url
    return Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5) if url else None


async def check(limit: Limit, subject: str) -> None:
    redis = get_redis()
    if redis is None:
        return
    key = f"{get_settings().rate_limit_prefix}:{limit.bucket}:{subject}"
    try:
        count, ttl_ms = await redis.eval(_SCRIPT, 1, key, limit.window_seconds * 1000)  # type: ignore[misc]
    except RedisError as exc:
        log.warning("rate_limit_unavailable", error=type(exc).__name__, bucket=limit.bucket)
        return
    if int(count) > limit.limit:
        raise RateLimited(retry_after=(int(ttl_ms) + 999) // 1000)


def rate_limit(limit: Limit) -> Callable[..., Awaitable[None]]:
    """Route dependency: `dependencies=[Depends(rate_limit(ORG_CREATE))]`."""

    async def _dep(user: AuthenticatedUser = Depends(get_current_user)) -> None:
        await check(limit, str(user.id))

    return _dep
