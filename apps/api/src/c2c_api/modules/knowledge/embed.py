"""Turns text into its meaning as 1,024 numbers, for searching files (E7-3).

An exception to "the gateway is the only code that calls a model" (AI_AGENT_SPECIFICATIONS): the
gateway only knows chat answers. This keeps to the same rules:

* One model for every stored number (``AI_EMBEDDING_MODEL``), on Cloudflare only. No backup is
  ever used: numbers from different models cannot be compared, and the backups are not cleared for
  client data. ``AI_PROVIDER=fake`` uses a simple built-in stand-in with its own model name, so its
  numbers are never compared with real ones.
* It counts in the gateway's daily units and stops at the same cap. When the allowance is used up
  (our cap or Cloudflare's HTTP 429) it returns ``None``: the caller keeps the text, which can be
  searched by its words meanwhile, and the numbers are filled in later.
* Only counts and timings are logged, never the text.
"""

from __future__ import annotations

import hashlib
import math
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import httpx
import structlog
from redis.asyncio import Redis

from c2c_api.ai.gateway import CLOUDFLARE_BASE, MemoryUsageCounter, RedisUsageCounter, UsageCounter, get_gateway
from c2c_api.core.config import get_settings

log = structlog.get_logger()

DIMENSIONS = 1024
BATCH = 16
REFUSED_PAUSE = 300.0  # after Cloudflare says no (429), seconds before asking again
# Cloudflare's price list for bge-m3: 1,075 units per million input tokens. Text is counted as one
# token per 4 characters when Cloudflare does not say.
UNITS_PER_MILLION_TOKENS = 1075.0


class Embedder(Protocol):
    model: str

    async def embed(self, texts: list[str], *, fill: bool = False) -> list[list[float]] | None: ...


def _units(tokens: int) -> float:
    return tokens * UNITS_PER_MILLION_TOKENS / 1_000_000


@dataclass
class FakeEmbedder:
    """Words hashed into 1,024 places: texts sharing words come out close. No network, no cost."""

    model: str = "fake-words-1024"

    async def embed(self, texts: list[str], *, fill: bool = False) -> list[list[float]] | None:
        out = []
        for t in texts:
            v = [0.0] * DIMENSIONS
            for word in re.findall(r"\w+", t.lower()):
                if len(word) > 2:
                    v[int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % DIMENSIONS] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out


class CloudflareEmbedder:
    def __init__(self, account: str, token: str, model: str, transport: httpx.AsyncBaseTransport | None = None):
        self.model = model
        self._refused_until = 0.0
        self._client = httpx.AsyncClient(
            base_url=CLOUDFLARE_BASE.format(account=account),
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
            transport=transport,
        )

    async def embed(self, texts: list[str], *, fill: bool = False) -> list[list[float]] | None:
        if time.monotonic() < self._refused_until:  # refused a moment ago: search by words meanwhile
            log.info("knowledge.embed_skipped", reason="recently_refused", texts=len(texts))
            return None
        gateway = get_gateway()
        guess = _units(sum(len(t) for t in texts) // 4 + len(texts))
        limit = gateway.daily_unit_limit
        if limit and await gateway.counter.used_today() + guess > limit:
            log.info("knowledge.embed_skipped", reason="daily_limit", texts=len(texts))
            return None
        share = get_settings().ai_embedding_fill_daily_units
        if fill and await fill_counter().used_today() + guess > share:
            log.info("knowledge.embed_skipped", reason="fill_share", texts=len(texts))
            return None
        started = time.monotonic()
        try:
            r = await self._client.post("/embeddings", json={"model": self.model, "input": texts})
        except httpx.HTTPError as exc:
            log.warning("knowledge.embed_failed", error=type(exc).__name__, texts=len(texts))
            return None
        if r.status_code == 429:
            self._refused_until = time.monotonic() + REFUSED_PAUSE
            log.info("knowledge.embed_skipped", reason="provider_limit", texts=len(texts))
            return None
        if r.status_code >= 400:
            log.warning("knowledge.embed_failed", status=r.status_code, texts=len(texts))
            return None
        try:
            body = r.json()
            vectors = [item["embedding"] for item in sorted(body["data"], key=lambda d: d.get("index", 0))]
        except (ValueError, KeyError, TypeError):
            log.warning("knowledge.embed_failed", error="bad_answer", texts=len(texts))
            return None
        if len(vectors) != len(texts) or any(len(v) != DIMENSIONS for v in vectors):
            # Refuse rather than store numbers of the wrong size (the column holds exactly 1,024).
            log.error("knowledge.embed_failed", error="wrong_size", texts=len(texts))
            return None
        tokens = (body.get("usage") or {}).get("prompt_tokens") or sum(len(t) for t in texts) // 4
        units = _units(int(tokens))
        await gateway.counter.add(units)
        if fill:
            await fill_counter().add(units)
        log.info(
            "knowledge.embedded",
            model=self.model,
            texts=len(texts),
            tokens=tokens,
            units=round(units, 3),
            latency_ms=int((time.monotonic() - started) * 1000),
        )
        return [[float(x) for x in v] for v in vectors]


@lru_cache
def fill_counter() -> UsageCounter:
    """Units used today for filling in pieces' numbers (their own share of the daily units)."""
    s = get_settings()
    if s.redis_url:
        return RedisUsageCounter(Redis.from_url(s.redis_url), f"{s.rate_limit_prefix}:knowledge-fill")
    return MemoryUsageCounter()


@lru_cache
def get_embedder() -> Embedder:
    s = get_settings()
    if s.ai_provider == "cloudflare" and s.cloudflare_account_id and s.cloudflare_ai_token is not None:
        return CloudflareEmbedder(
            s.cloudflare_account_id, s.cloudflare_ai_token.get_secret_value(), s.ai_embedding_model
        )
    return FakeEmbedder()


def as_vector(v: list[float]) -> str:
    """The text form pgvector's vector and halfvec types read: [0.1,0.2,...]."""
    return "[" + ",".join(f"{x:.6g}" for x in v) + "]"
