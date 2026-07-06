"""Tests for RequestIDMiddleware."""

from httpx import AsyncClient

from opspilot.core.middleware import REQUEST_ID_HEADER


async def test_response_includes_a_generated_request_id(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    assert REQUEST_ID_HEADER in response.headers
    assert response.headers[REQUEST_ID_HEADER].startswith("req_")


async def test_incoming_request_id_is_echoed_back(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/health", headers={REQUEST_ID_HEADER: "req_caller_supplied"}
    )

    assert response.headers[REQUEST_ID_HEADER] == "req_caller_supplied"
