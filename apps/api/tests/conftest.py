"""Test fixtures.

DB tests run against a real PostgreSQL 16 (+pgvector): TEST_DATABASE_URL if set (a superuser
postgresql:// URL), otherwise an embedded server from the `pgserver` package. Migrations run as
the superuser (owner); the app connects as a separate NOBYPASSRLS login role, as in production.
All data here is synthetic (DECISION_LOG D-17).
"""

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import jwt
import pytest
from httpx import ASGITransport, AsyncClient

API_DIR = Path(__file__).resolve().parents[1]
TEST_JWT_SECRET = "test-only-secret-not-used-anywhere-else-0123456789"
TEST_SUPABASE_URL = "http://supabase.test"
APP_DB_USER = "c2c_api_test"
APP_DB_PASSWORD = "test-only-password"

# Settings must be in place before the app module is imported.
os.environ.update(
    ENVIRONMENT="test",
    SUPABASE_URL=TEST_SUPABASE_URL,
    SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
    LOG_LEVEL="WARNING",
    # Rate limiting: only against a Redis named for tests (never picks up a developer's .env), and
    # under a per-run key prefix so runs never see each other's counters.
    REDIS_URL=os.environ.get("TEST_REDIS_URL", ""),
    RATE_LIMIT_PREFIX=f"c2c:test:{uuid.uuid4().hex[:8]}",
    # AI: always the built-in simulated provider in tests (never a developer's real key).
    AI_PROVIDER="fake",
)
if os.environ.get("C2C_EVAL") != "1":  # evals check what real requests do: the defaults
    # Most scripted tests answer the Executive AI's combining step, so they keep it, on the large model:
    # it still runs when two or three specialists share a request. test_fewer_neurons_db.py tests the
    # defaults (one specialist answers directly; planning and combining on the small model).
    os.environ.update(AI_SINGLE_ANSWER_DIRECT="false", AI_EXECUTIVE_TIER="large")


def make_token(
    user_id: uuid.UUID | None = None,
    email: str | None = None,
    *,
    secret: str = TEST_JWT_SECRET,
    aud: str = "authenticated",
    iss: str = f"{TEST_SUPABASE_URL}/auth/v1",
    exp_offset: int = 3600,
    include_email: bool = True,
    aal: str = "aal1",
) -> str:
    user_id = user_id or uuid.uuid4()
    claims: dict = {"sub": str(user_id), "aud": aud, "iss": iss, "exp": int(time.time()) + exp_offset, "aal": aal}
    if include_email:
        claims["email"] = email or f"user-{user_id.hex[:8]}@example.com"
    return jwt.encode(claims, secret, algorithm="HS256")


class TestUser:
    __test__ = False  # not a pytest test class

    def __init__(self, label: str, *, aal: str = "aal1") -> None:
        self.id = uuid.uuid4()
        self.email = f"{label}-{self.id.hex[:6]}@example.com"
        self.token = make_token(self.id, self.email, aal=aal)

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    @property
    def mfa_headers(self) -> dict[str, str]:
        """Same person, in a session that passed two-factor sign-in (aal2)."""
        return {"Authorization": f"Bearer {make_token(self.id, self.email, aal='aal2')}"}


def _run_sql(dsn: str, sql: str) -> None:
    """Run admin SQL in its own thread + event loop (safe inside pytest-asyncio's loop)."""
    import asyncpg

    async def go() -> None:
        conn = await asyncpg.connect(dsn)
        try:
            await conn.execute(sql)
        finally:
            await conn.close()

    errors: list[BaseException] = []

    def target() -> None:
        try:
            asyncio.run(go())
        except BaseException as exc:  # re-raised in the caller
            errors.append(exc)

    t = threading.Thread(target=target)
    t.start()
    t.join()
    if errors:
        raise errors[0]


def _with_db(url: str, db: str) -> str:
    return url.rsplit("/", 1)[0] + f"/{db}"


@pytest.fixture(scope="session")
def database() -> Iterator[dict[str, str]]:
    handle = None
    raw = os.environ.get("TEST_DATABASE_URL")
    if not raw:
        try:
            import pgserver
        except ImportError:
            pytest.skip("No TEST_DATABASE_URL and pgserver is not installed")
        data_dir = tempfile.mkdtemp(prefix="c2c-pg-")
        server = pgserver.get_server(data_dir, cleanup_mode="stop")
        raw = server.get_uri()
        handle = (server, data_dir)

    db_name = f"c2c_test_{uuid.uuid4().hex[:8]}"
    _run_sql(raw, f"CREATE DATABASE {db_name}")
    admin_dsn = _with_db(raw, db_name)
    owner_url = admin_dsn.replace("postgresql://", "postgresql+asyncpg://", 1)

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_DIR,
        env={**os.environ, "MIGRATION_DATABASE_URL": owner_url},
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"alembic upgrade failed:\n{result.stdout}\n{result.stderr}")

    _run_sql(
        admin_dsn,
        f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_DB_USER}') THEN "  # noqa: S608 — module constants, not input
        f"CREATE ROLE {APP_DB_USER} LOGIN PASSWORD '{APP_DB_PASSWORD}' NOSUPERUSER NOBYPASSRLS IN ROLE c2c_app; "
        f"END IF; END $$",
    )
    hostpart = admin_dsn.split("@", 1)[1]
    app_dsn = f"postgresql://{APP_DB_USER}:{APP_DB_PASSWORD}@{hostpart}"
    yield {"admin_dsn": admin_dsn, "app_dsn": app_dsn, "owner_url": owner_url}

    if handle is not None:
        server, data_dir = handle
        try:
            server.cleanup()
        finally:
            shutil.rmtree(data_dir, ignore_errors=True)


@pytest.fixture(scope="session")
async def client(database: dict[str, str]) -> AsyncIterator[AsyncClient]:
    os.environ["DATABASE_URL"] = database["app_dsn"].replace("postgresql://", "postgresql+asyncpg://", 1)
    from c2c_api.core import config, db

    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()
    from c2c_api.core import ratelimit

    ratelimit.get_redis.cache_clear()
    from c2c_api.main import create_app

    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://api.test") as c:
        yield c
    await db.get_engine().dispose()


@pytest.fixture
async def app_conn(database: dict[str, str]):  # type: ignore[no-untyped-def]
    """Raw connection as the runtime API role, to assert RLS directly in SQL."""
    import asyncpg

    conn = await asyncpg.connect(database["app_dsn"])
    try:
        yield conn
    finally:
        await conn.close()


@pytest.fixture
async def admin_conn(database: dict[str, str]):  # type: ignore[no-untyped-def]
    import asyncpg

    conn = await asyncpg.connect(database["admin_dsn"])
    try:
        yield conn
    finally:
        await conn.close()


@pytest.fixture
async def unit_client() -> AsyncIterator[AsyncClient]:
    """App client for tests that never reach the database (auth failures, liveness)."""
    from c2c_api.main import create_app

    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://api.test") as c:
        yield c
