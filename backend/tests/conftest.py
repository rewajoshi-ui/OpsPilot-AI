"""Shared pytest fixtures.

Required settings (JWT_SECRET_KEY, DATABASE_URL) have no safe default —
deliberately, per core/config.py — so tests set them here, once, rather
than relying on a real .env existing in CI or on a fresh clone.
"""

import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("ENVIRONMENT", "ci")

# Importing this populates Base.metadata with every table (see
# domain/models/__init__.py) — required before create_all can do anything.
import opspilot.domain.models  # noqa: E402,F401
from opspilot.agents.graph import graph_session  # noqa: E402
from opspilot.api.v1.permissions import authorize_management  # noqa: E402
from opspilot.core.config import CheckpointBackend, get_settings  # noqa: E402
from opspilot.db.base import Base  # noqa: E402
from opspilot.db.session import get_db_session  # noqa: E402
from opspilot.main import create_app  # noqa: E402  (must follow env setup above)


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """An HTTPX client wired directly to the app via ASGI transport.

    No real network socket, no running server needed — this is why
    tests are fast. Note: plain ASGITransport does not trigger FastAPI's
    lifespan (startup/shutdown) events, so `get_engine()` /
    `get_redis_client()` are not called here — fine for now, since no
    route in this milestone touches the database or Redis. Once routes
    depend on either, this fixture should switch to a transport that
    drives lifespan explicitly (e.g. the `asgi-lifespan` package).
    """
    app = create_app()
    # raise_app_exceptions=False: Starlette's ServerErrorMiddleware sends
    # the 500 response for an unhandled exception and then deliberately
    # re-raises it (so a real ASGI server can log it after the response
    # is already on the wire). httpx's default (True) treats that re-raise
    # as fatal and raises it to the test instead of returning the response
    # — so any test hitting an unhandled exception would see a raw
    # traceback instead of the 500 the client actually received. This
    # only changes what the *test transport* does with an already-sent
    # response; production (uvicorn) is unaffected either way.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


@pytest.fixture(scope="session")
async def db_engine() -> AsyncIterator[AsyncEngine]:
    """A real Postgres engine, schema created once for the whole test session.

    Model/repository tests need real Postgres — native enums, JSONB, and
    pgvector's `Vector` type have no meaningful SQLite equivalent, and a
    fake would test the fake, not the schema. If nothing is listening at
    `DATABASE_URL`, every test using this fixture (directly or via
    `db_session`) is skipped with a clear reason rather than failing with
    a raw connection traceback.
    """
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)

    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await conn.run_sync(Base.metadata.create_all)
        # Initialize durable checkpoint tables outside each test's rollback transaction.
        pg_settings = get_settings().model_copy(
            update={"checkpoint_backend": CheckpointBackend.POSTGRES}
        )
        async with graph_session(pg_settings, setup=True):
            pass
    except Exception as exc:
        # Deliberately broad: any failure to reach Postgres here should
        # degrade to a skip, not a hard failure, regardless of which
        # exact exception type it surfaces as.
        await engine.dispose()
        pytest.skip(f"No reachable Postgres at DATABASE_URL for model/repository tests: {exc}")

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """One test = one transaction, always rolled back — no manual cleanup
    between tests, and tests never see each other's data.

    `join_transaction_mode="create_savepoint"` matters here: Platform
    Services' repositories call `commit()` as part of normal use-case
    flow (see `repositories/base.py`). Without this, a service's internal
    `commit()` would commit the *outer* transaction started below, and
    the `transaction.rollback()` in teardown would have nothing left to
    roll back. With it, an inner `commit()` only releases a SAVEPOINT —
    the outer transaction, and this fixture's isolation guarantee, stays
    intact regardless of what application code does with its session.
    """
    connection = await db_engine.connect()
    transaction = await connection.begin()
    session_factory = async_sessionmaker(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = session_factory()

    yield session

    await session.close()
    await transaction.rollback()
    await connection.close()


@pytest.fixture
async def db_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """An HTTP client for endpoint tests that actually touch the database.

    Overrides `get_db_session` so every request in a test reuses the same
    transactional `db_session` — writes a test makes are visible to
    subsequent requests in that same test, and are rolled back afterward
    by `db_session`'s own teardown. Use this instead of `client` for any
    endpoint that reads or writes the database.
    """
    app = create_app()

    async def override() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = override
    # Legacy CRUD contract tests isolate business handlers; auth tests use strict_client.
    app.dependency_overrides[authorize_management] = lambda: None

    # See `client` fixture above for why raise_app_exceptions=False.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


async def session_override(session: AsyncSession) -> AsyncIterator[AsyncSession]:
    yield session
