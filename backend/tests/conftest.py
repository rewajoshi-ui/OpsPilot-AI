"""Shared pytest fixtures.

Required settings (JWT_SECRET_KEY, DATABASE_URL) have no safe default —
deliberately, per core/config.py — so tests set them here, once, rather
than relying on a real .env existing in CI or on a fresh clone.
"""

import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("ENVIRONMENT", "ci")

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
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client
