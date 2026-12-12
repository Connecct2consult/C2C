"""Database engine and tenant-scoped sessions.

Every request runs inside one transaction. The authenticated user id (and, for org-scoped
routes, the verified organisation id) are written with `set_config(..., is_local => true)`, so
PostgreSQL Row Level Security sees them and they vanish when the transaction ends — a pooled
connection can never leak one request's tenant into the next.
"""

from collections.abc import AsyncIterator
from functools import lru_cache
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from c2c_api.core.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
    )


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def set_user_context(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(text("SELECT set_config('app.current_user_id', :v, true)"), {"v": str(user_id)})


async def set_org_context(session: AsyncSession, org_id: UUID) -> None:
    await session.execute(text("SELECT set_config('app.current_org_id', :v, true)"), {"v": str(org_id)})


async def session_scope() -> AsyncIterator[AsyncSession]:
    """One transaction per request; commits on success, rolls back on any exception."""
    async with get_sessionmaker()() as session, session.begin():
        yield session
