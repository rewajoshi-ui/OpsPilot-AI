"""Tests for global exception handling.

Builds a tiny standalone FastAPI app (not the real `opspilot` app) with
routes that deliberately raise each kind of error, so these tests exercise
exactly the exception-handling wiring in isolation, independent of
whatever real routes exist later.
"""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from opspilot.core.error_handlers import register_exception_handlers
from opspilot.core.exceptions import NotFoundError
from opspilot.core.middleware import RequestIDMiddleware


class _Body(BaseModel):
    name: str


def _build_test_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)
    register_exception_handlers(app)

    @app.get("/boom/not-found")
    async def raise_not_found() -> None:
        raise NotFoundError("Incident not found.")

    @app.get("/boom/unexpected")
    async def raise_unexpected() -> None:
        raise RuntimeError("Something genuinely broke.")

    @app.post("/validate")
    async def validate_body(body: _Body) -> _Body:
        return body

    return app


@pytest.fixture
async def error_client() -> AsyncIterator[AsyncClient]:
    app = _build_test_app()
    # raise_app_exceptions=False: this fixture's whole purpose is to
    # assert on the 500 response for an unhandled exception. Starlette's
    # ServerErrorMiddleware sends that response and then re-raises the
    # original exception (by design, so a real ASGI server can log it);
    # httpx's default transport treats that re-raise as fatal and raises
    # it to pytest instead of returning the response it already received.
    # See conftest.py's `client` fixture for the same reasoning.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


async def test_app_error_returns_structured_envelope(error_client: AsyncClient) -> None:
    response = await error_client.get("/boom/not-found")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["message"] == "Incident not found."
    assert body["error"]["request_id"].startswith("req_")


async def test_unexpected_exception_returns_generic_500(error_client: AsyncClient) -> None:
    response = await error_client.get("/boom/unexpected")

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    # The real exception message must never leak to the client.
    assert "Something genuinely broke" not in body["error"]["message"]


async def test_validation_error_returns_422_with_field_detail(error_client: AsyncClient) -> None:
    response = await error_client.post("/validate", json={})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "name" in body["error"]["message"]
