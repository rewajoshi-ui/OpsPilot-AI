"""Tests for user-service."""

import os
import time

os.environ.setdefault("CHAOS_MODE", "true")
os.environ.setdefault("ENVIRONMENT", "ci")

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from user_service.main import create_app  # noqa: E402


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "user-service"


async def test_get_existing_user(client: AsyncClient) -> None:
    response = await client.get("/users/u1")

    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == "u1"
    assert body["status"] == "active"


async def test_get_unknown_user_returns_404(client: AsyncClient) -> None:
    response = await client.get("/users/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_get_user_status(client: AsyncClient) -> None:
    response = await client.get("/users/u4/status")

    assert response.status_code == 200
    assert response.json() == "suspended"


async def test_get_and_update_preferences(client: AsyncClient) -> None:
    get_response = await client.get("/users/u2/preferences")
    assert get_response.status_code == 200
    assert get_response.json()["theme"] == "light"

    update_response = await client.patch("/users/u2/preferences", json={"theme": "dark"})
    assert update_response.status_code == 200
    assert update_response.json()["theme"] == "dark"
    # Untouched fields must survive a partial update.
    assert update_response.json()["email_notifications"] is True


async def test_chaos_inject_forces_http_500(client: AsyncClient) -> None:
    inject_response = await client.post("/__chaos/inject", json={"fault_type": "http_500"})
    assert inject_response.status_code == 201
    assert inject_response.json()["active"] is True

    business_response = await client.get("/users/u1")
    assert business_response.status_code == 500
    assert business_response.json()["error"]["code"] == "CHAOS_INJECTED_FAILURE"

    # Health must stay reliable even while a fault is active.
    health_response = await client.get("/health")
    assert health_response.status_code == 200

    clear_response = await client.delete("/__chaos/inject")
    assert clear_response.status_code == 200
    assert clear_response.json()["active"] is False

    recovered_response = await client.get("/users/u1")
    assert recovered_response.status_code == 200


async def test_chaos_inject_adds_latency(client: AsyncClient) -> None:
    inject_response = await client.post(
        "/__chaos/inject", json={"fault_type": "latency", "latency_ms": 200}
    )
    assert inject_response.status_code == 201

    start = time.monotonic()
    response = await client.get("/users/u1")
    elapsed = time.monotonic() - start

    assert response.status_code == 200
    assert elapsed >= 0.2

    await client.delete("/__chaos/inject")


async def test_chaos_status_reports_inactive_by_default(client: AsyncClient) -> None:
    response = await client.get("/__chaos/status")

    assert response.status_code == 200
    assert response.json()["active"] is False


async def test_chaos_disabled_when_chaos_mode_false() -> None:
    """Chaos endpoints must refuse to do anything when CHAOS_MODE is off
    — separate app instance, constructed with chaos_mode=False directly,
    so this doesn't depend on (or fight) the cached global Settings.
    """
    from fastapi import FastAPI

    from user_service.chaos import build_chaos_router, register_chaos_exception_handler
    from user_service.config import Settings
    from user_service.errors import register_error_handlers
    from user_service.middleware import RequestIDMiddleware

    settings = Settings(chaos_mode=False)
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)
    register_error_handlers(app)
    register_chaos_exception_handler(app)
    app.include_router(build_chaos_router(settings))

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/__chaos/inject", json={"fault_type": "http_500"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CHAOS_MODE_DISABLED"
