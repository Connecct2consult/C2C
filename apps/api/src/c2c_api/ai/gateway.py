"""The one door to AI models (D-09, D-10).

* Which provider and models are used is configuration (``AI_PROVIDER``, ``AI_MODEL_LARGE``,
  ``AI_MODEL_SMALL``), not code, so moving to another provider is a settings change.
* A daily usage cap (``AI_DAILY_UNIT_LIMIT``) stops calls before the free allowance runs out.
  Cloudflare's free plan also refuses calls past its own allowance and never charges, so the cap
  is a courtesy that turns "provider error" into a clear message, not the only protection.
* A provider not cleared for client data (``allowed_for_client_data``) never receives it.
* Free backups (NVIDIA, Cerebras, Groq; D-09) are tried in order when the main provider cannot do
  the job: its allowance is used up (our cap or its HTTP 429), it fails, or its answer could not be
  used (``skip``). None is cleared for client data, so they only ever answer for companies holding
  made-up data (``client_data=False``).
* Each call is logged with provider, model, purpose, organisation, tokens, units and timing.
  Prompt and answer text are never logged.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Literal, Protocol
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from c2c_api.ai.providers import (
    Completion,
    FakeProvider,
    LLMProvider,
    Message,
    OpenAICompatibleProvider,
    ProviderError,
    ProviderLimitReached,
)
from c2c_api.core.config import Settings, get_settings

log = structlog.get_logger()

Tier = Literal["large", "small"]

CLOUDFLARE_BASE = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1"
# Free backups for testing, in the order they are tried (D-09).
BACKUP_BASES = {
    "nvidia": "https://integrate.api.nvidia.com/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "groq": "https://api.groq.com/openai/v1",
}


class AIDailyLimitReached(ProviderError):
    """Today's AI allowance is used up. It resets at 00:00 UTC."""

    retryable = True


class ClientDataNotAllowed(ProviderError):
    """The configured provider is not cleared to receive client organisations' data (D-09)."""


class UsageCounter(Protocol):
    async def used_today(self) -> float: ...
    async def add(self, units: float) -> None: ...


def _today() -> str:
    return dt.datetime.now(dt.UTC).date().isoformat()


@dataclass
class MemoryUsageCounter:
    """For tests and for a laptop without Redis."""

    totals: dict[str, float] = field(default_factory=dict)

    async def used_today(self) -> float:
        return self.totals.get(_today(), 0.0)

    async def add(self, units: float) -> None:
        self.totals[_today()] = self.totals.get(_today(), 0.0) + units


class RedisUsageCounter:
    """Shared across API instances. If Redis is unreachable the cap is skipped (logged): the
    provider's own free limit still stops calls, and an outage must not stop the product."""

    def __init__(self, redis: Redis, prefix: str) -> None:
        self._redis = redis
        self._prefix = prefix

    def _key(self) -> str:
        return f"{self._prefix}:ai-units:{_today()}"

    async def used_today(self) -> float:
        try:
            value = await self._redis.get(self._key())
        except RedisError:
            log.warning("ai.usage_counter_unavailable")
            return 0.0
        return float(value) if value is not None else 0.0

    async def add(self, units: float) -> None:
        try:
            key = self._key()
            await self._redis.incrbyfloat(key, units)
            await self._redis.expire(key, 3 * 24 * 3600)
        except RedisError:
            log.warning("ai.usage_counter_unavailable")


@dataclass(frozen=True, slots=True)
class Backup:
    """A provider tried when the main one's allowance is used up, with its own model names."""

    provider: LLMProvider
    model_large: str
    model_small: str

    def model_for(self, tier: Tier) -> str:
        return self.model_large if tier == "large" else self.model_small


@dataclass
class Gateway:
    provider: LLMProvider
    model_large: str
    model_small: str
    daily_unit_limit: float
    counter: UsageCounter
    backups: list[Backup] = field(default_factory=list)

    def model_for(self, tier: Tier) -> str:
        return self.model_large if tier == "large" else self.model_small

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        purpose: str,
        tier: Tier = "small",
        org_id: UUID | None = None,
        client_data: bool = True,
        max_tokens: int = 1500,
        temperature: float = 0.2,
        json_schema: dict[str, Any] | None = None,
        skip: Collection[str] = (),
    ) -> Completion:
        """``client_data``: the messages contain a client organisation's data (the default, to be
        safe). ``purpose``: a short label such as ``executive.plan`` for the usage log. ``skip``:
        providers whose last answer to this could not be used: they are asked last, so another
        one answers if this company may use one."""
        routes = [Backup(self.provider, self.model_large, self.model_small), *self.backups]
        routes = [r for r in routes if r.provider.allowed_for_client_data or not client_data]
        if not routes:
            raise ClientDataNotAllowed(f"{self.provider.name} may not receive client data")
        routes.sort(key=lambda r: r.provider.name in skip)  # stable: the others keep their order
        capped = self.daily_unit_limit > 0 and await self.counter.used_today() >= self.daily_unit_limit
        limited: ProviderError | None = None
        failed: ProviderError | None = None  # the first failure that is not a used-up allowance
        for route in routes:
            if capped and route.provider is self.provider:
                continue  # our own daily stop applies to the main provider (its units)
            model = route.model_for(tier)
            try:
                result = await route.provider.complete(
                    messages, model=model, max_tokens=max_tokens, temperature=temperature, json_schema=json_schema
                )
            except ProviderError as exc:
                log.warning(
                    "ai.call_failed",
                    provider=route.provider.name,
                    model=model,
                    purpose=purpose,
                    org_id=str(org_id) if org_id else None,
                    error=type(exc).__name__,
                    status=exc.status,
                )
                exc.provider, exc.model = route.provider.name, model
                if isinstance(exc, ProviderLimitReached):
                    limited = exc
                else:
                    failed = failed or exc
                continue  # this one cannot do it: try the next
            break
        else:
            if failed is not None:
                raise failed
            if capped or limited is None:
                raise AIDailyLimitReached("today's AI allowance is used up")
            raise limited
        # The cap counts provider units (Cloudflare neurons); simulated answers cost nothing.
        if result.units > 0:
            await self.counter.add(result.units)
        log.info(
            "ai.call",
            provider=result.provider,
            model=result.model,
            purpose=purpose,
            org_id=str(org_id) if org_id else None,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            units=round(result.units, 3),
            latency_ms=result.latency_ms,
            simulated=result.simulated,
        )
        return result


def build_provider(settings: Settings) -> LLMProvider:
    if settings.ai_provider == "cloudflare":
        if not settings.cloudflare_account_id or settings.cloudflare_ai_token is None:
            raise RuntimeError("AI_PROVIDER=cloudflare needs CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_AI_TOKEN")
        return OpenAICompatibleProvider(
            name="cloudflare",
            base_url=CLOUDFLARE_BASE.format(account=settings.cloudflare_account_id),
            api_key=settings.cloudflare_ai_token.get_secret_value(),
            # Cloudflare does not train on or keep prompts (D-09).
            allowed_for_client_data=True,
            timeout_seconds=settings.ai_timeout_seconds,
            # Less hidden thinking, fewer neurons (founder, 2026-12-30).
            extra_body={"reasoning_effort": settings.ai_reasoning_effort},
        )
    return FakeProvider()


# NVIDIA's Nemotron models think before answering by default, and the thinking counts against
# max_tokens: on longer work it used the whole limit and left an empty answer (tested 2026-12-22).
BACKUP_EXTRA: dict[str, dict[str, Any]] = {"nvidia": {"chat_template_kwargs": {"enable_thinking": False}}}


def build_backups(settings: Settings) -> list[Backup]:
    """The free backups whose keys are set, in order. Never cleared for client data (D-09)."""
    keys = {
        "nvidia": (settings.nvidia_api_key, settings.nvidia_model_large, settings.nvidia_model_small),
        "cerebras": (settings.cerebras_api_key, settings.cerebras_model_large, settings.cerebras_model_small),
        "groq": (settings.groq_api_key, settings.groq_model_large, settings.groq_model_small),
    }
    return [
        Backup(
            OpenAICompatibleProvider(
                name=name,
                base_url=BACKUP_BASES[name],
                api_key=key.get_secret_value(),
                allowed_for_client_data=False,
                timeout_seconds=settings.ai_timeout_seconds,
                extra_body=BACKUP_EXTRA.get(name),
            ),
            large,
            small,
        )
        for name, (key, large, small) in keys.items()
        if key is not None and key.get_secret_value()
    ]


@lru_cache
def get_gateway() -> Gateway:
    settings = get_settings()
    counter: UsageCounter
    if settings.redis_url:
        counter = RedisUsageCounter(Redis.from_url(settings.redis_url), settings.rate_limit_prefix)
    else:
        counter = MemoryUsageCounter()
    return Gateway(
        provider=build_provider(settings),
        model_large=settings.ai_model_large,
        model_small=settings.ai_model_small,
        daily_unit_limit=settings.ai_daily_unit_limit,
        counter=counter,
        backups=build_backups(settings),
    )
