"""Async SQLAlchemy engine and session management.

No ORM models or repositories live here yet (Phase 2's schema becomes real
SQLAlchemy models in a later milestone) — this module only owns the
connection lifecycle: one engine per process, one session per request.

Sessions are handed out via `get_db_session`, a FastAPI dependency, so
route handlers never construct a session themselves and tests can override
the dependency with a transactional test session.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from opspilot.core.config import Settings, get_settings


def create_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url,
        echo=settings.environment.value == "local",
        pool_pre_ping=True,
    )


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = create_engine(get_settings())
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _session_factory


async def get_db_session() -> AsyncGenerator[AsyncSession]:
    """FastAPI dependency yielding a request-scoped async session."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        yield session
