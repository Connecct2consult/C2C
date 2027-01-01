"""Application settings, loaded from environment variables (never hard-coded secrets)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "staging", "production"] = "development"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    log_level: str = "INFO"
    # Error reports (SOFT_LAUNCH A8). Unset = Sentry off (development, tests).
    sentry_dsn: SecretStr | None = None
    sentry_traces_sample_rate: float = 0.1
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # Runtime connection: a NON-owner role without BYPASSRLS (see DECISION_LOG D-06).
    database_url: SecretStr = SecretStr("postgresql+asyncpg://c2c_api:change-me@127.0.0.1:54322/postgres")

    # Supabase Auth. Either a JWKS endpoint (asymmetric keys, preferred) or the legacy HS256 secret.
    supabase_url: str = "http://127.0.0.1:54321"
    supabase_jwt_secret: SecretStr | None = None
    supabase_jwt_audience: str = "authenticated"
    # Supabase admin key, used to remove two-factor factors when someone uses a recovery code (or an
    # operator resets two-factor) and for the private file storage (core/storage.py). Unset = recovery
    # codes cannot be redeemed and files cannot be added.
    supabase_secret_key: SecretStr | None = None

    # Virus scanner (ClamAV) for uploaded files. Unset = no scanner: only companies with made-up data
    # may upload, and their files are marked "not scanned" (modules/files).
    clamav_host: str | None = None
    clamav_port: int = 3310
    # Cloudmersive, an outside scanning service, used only when ClamAV is not set (D-36). Each file is
    # sent to them, so it never opens uploads for real clients: companies with made-up data only.
    cloudmersive_api_key: SecretStr | None = None

    # Rate limiting (Redis). Unset = limiter off: allowed in development/test only (see validator).
    redis_url: str | None = None
    rate_limit_prefix: str = "c2c:rl"

    invitation_ttl_hours: int = 168

    # Cal booking webhook (E3-7): the signing secret set on the Cal webhook. Unset = endpoint off.
    cal_webhook_secret: SecretStr | None = None
    web_base_url: str = "http://localhost:3000"

    # AI gateway (DECISION_LOG D-09). "fake" = built-in scripted answers, labelled simulated,
    # no network and no cost (tests, CI, a laptop without a key). "cloudflare" = Workers AI.
    ai_provider: Literal["fake", "cloudflare"] = "fake"
    cloudflare_account_id: str | None = None
    cloudflare_ai_token: SecretStr | None = None
    ai_model_large: str = "@cf/openai/gpt-oss-120b"
    ai_model_small: str = "@cf/openai/gpt-oss-20b"
    # Neurons (founder, 2026-12-30: about 100-120 a request, not 300). gpt-oss writes hidden thinking
    # before it answers, and Cloudflare charges for it: "low" cut it by more than half in a test, and
    # it no longer uses up the answer's token limit. Sent to Cloudflare only.
    ai_reasoning_effort: Literal["low", "medium", "high"] = "low"
    # The Executive AI's planning and combining are short, structured steps: the small model does them
    # for about half the neurons. "large" puts them back on the large model.
    ai_executive_tier: Literal["large", "small"] = "small"
    # When one specialist does the work, their answer goes to the person as it is, with the "Prepared by"
    # line, instead of a third model call that rewrites it. Two or three specialists are still combined.
    ai_single_answer_direct: bool = True
    # Our own stop at the provider's free allowance (Cloudflare: 10,000 neurons a day, reset 00:00
    # UTC). All of it is used before any backup (user, 2026-12-24); the free plan refuses calls past
    # it, never charges. 0 = no cap of our own.
    ai_daily_unit_limit: float = 10000
    # File search (E7-3): one model for every stored number, on Cloudflare only (never a backup:
    # numbers from different models cannot be compared). Counted in the same daily units as above.
    ai_embedding_model: str = "@cf/baai/bge-m3"
    # Filling in numbers for files' pieces may use at most this many of the daily units, so a company
    # adding many files cannot use up what every company's AI requests share. Questions are not capped.
    ai_embedding_fill_daily_units: float = 1000
    # Free backups for testing (D-09), tried in this order when Cloudflare's allowance is used up.
    # Each is used only when its key is set, and only for companies listed in
    # c2c.ai_test_organizations (made-up data): their terms allow testing only or let them keep
    # prompts, so the gateway never sends them a real client's data.
    # ai_backups_for_all lets every company use them. Founder, 2026-12-25: on while there are no real
    # clients. MUST be off (the default) before the first real client; refused in production.
    ai_backups_for_all: bool = False
    nvidia_api_key: SecretStr | None = None
    # NVIDIA retired gpt-oss (HTTP 410, Dec 2026). Tested live on 22 Dec 2026; one model for both
    # tiers until a smaller one has been tested.
    nvidia_model_large: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    nvidia_model_small: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    cerebras_api_key: SecretStr | None = None
    cerebras_model_large: str = "gpt-oss-120b"
    cerebras_model_small: str = "gpt-oss-120b"
    groq_api_key: SecretStr | None = None
    groq_model_large: str = "openai/gpt-oss-120b"
    groq_model_small: str = "openai/gpt-oss-20b"
    ai_timeout_seconds: float = 60
    # AI credits (backlog E2-7; spec Part 12). What a request costs: provider units (Cloudflare
    # neurons, which already reflect the model and tokens) per credit, plus a charge per tool used.
    # Placeholder rates until the founder sets prices. A request needs ai_task_min_credits
    # available to start and sets aside up to ai_task_reserve_credits while it runs; it stops once
    # its work reaches what it set aside, and a balance never goes below zero (migration 0025).
    # The reservation matches ai_task_max_credits, so a company with enough credits gets the full
    # per-request limit.
    ai_units_per_credit: float = 100
    ai_credits_per_tool_call: float = 0.1
    ai_task_reserve_credits: float = 10
    ai_task_min_credits: float = 0.5
    # Limits per request (backlog E4-2), checked before every model call. Together with the
    # single hop (Executive -> one specialist, no further delegation), each AI employee's own tool
    # limit and ai_timeout_seconds per call, they bound what one request can take.
    ai_task_max_seconds: float = 300
    ai_task_max_model_calls: int = 20
    ai_task_max_credits: float = 10

    @property
    def supabase_issuer(self) -> str:
        return f"{self.supabase_url.rstrip('/')}/auth/v1"

    @property
    def supabase_jwks_url(self) -> str:
        return f"{self.supabase_issuer}/.well-known/jwks.json"

    @model_validator(mode="after")
    def _no_defaults_in_production(self) -> "Settings":
        if self.environment == "production" and "change-me" in self.database_url.get_secret_value():
            raise ValueError("DATABASE_URL must be set explicitly in production")
        if self.environment == "production" and self.ai_backups_for_all:
            raise ValueError("AI_BACKUPS_FOR_ALL must be off in production: the backups may keep prompts (D-09)")
        if self.environment in ("staging", "production") and not self.redis_url:
            raise ValueError("REDIS_URL is required outside development (rate limiting)")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
