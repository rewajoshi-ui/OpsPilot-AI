"""Tests for order-service.

Order creation calls user-service and notification-service over real
HTTP (see orders.py) — there's no test Postgres or docker-compose network
here, so these tests fake `httpx.AsyncClient` at the transport level
rather than mocking order_service's own functions. That keeps the tests
exercising the real request-building/response-parsing code in
`_verify_user_exists`/`_send_order_confirmation`, not a stand-in for it.
"""

import os
import time

os.environ.setdefault("CHAOS_MODE", "true")
os.environ.setdefault("ENVIRONMENT", "ci")

from collections.abc import AsyncIterator  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from order_service import orders  # noqa: E402
from order_service.main import create_app  # noqa: E402


class _FakeUpstreamTransport(httpx.AsyncBaseTransport):
    """A fake transport for the *outbound* httpx client order-service
    uses to call user-service/notification-service. Lets tests control
    exactly what those services "answer" without a real network call —
    the same purpose `respx` would serve, without adding a new
    dependency for one narrow use.
    """

    def __init__(
        self,
        *,
        user_service_status: int = 200,
        notification_service_status: int = 202,
        raise_connection_error_for: str | None = None,
    ) -> None:
        self._user_service_status = user_service_status
        self._notification_service_status = notification_service_status
        self._raise_connection_error_for = raise_connection_error_for

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)

        if self._raise_connection_error_for and self._raise_connection_error_for in url:
            raise httpx.ConnectError("Connection refused (faked)", request=request)

        if "/users/" in url:
            body = (
                {}
                if self._user_service_status == 404
                else {
                    "user_id": "u1",
                    "name": "Priya Sharma",
                    "email": "priya@example.com",
                    "status": "active",
                }
            )
            return httpx.Response(self._user_service_status, json=body, request=request)

        if "/notifications/" in url:
            body = {
                "notification_id": "ntf_fake",
                "channel": "email",
                "to": "u1@example.com",
                "status": "queued",
                "created_at": "2026-07-04T00:00:00Z",
            }
            return httpx.Response(self._notification_service_status, json=body, request=request)

        raise AssertionError(f"Unexpected outbound URL in test: {url}")


@pytest.fixture
async def client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    # In-memory demo state must be fresh for each independent test.
    monkeypatch.setattr(orders, "_ORDERS", {})
    app = create_app()
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


def _patch_upstream(
    monkeypatch: pytest.MonkeyPatch, fake_transport: httpx.AsyncBaseTransport
) -> None:
    """Points every `httpx.AsyncClient()` order-service constructs (in
    orders.py) at the fake transport instead of the real network.
    """
    real_init = httpx.AsyncClient.__init__

    def patched_init(self: httpx.AsyncClient, *args: object, **kwargs: object) -> None:
        kwargs["transport"] = fake_transport
        real_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", patched_init)


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["service"] == "order-service"


async def test_create_order_succeeds_when_user_exists(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_upstream(monkeypatch, _FakeUpstreamTransport())

    response = await client.post(
        "/orders", json={"user_id": "u1", "items": [{"product_id": "p1", "quantity": 2}]}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["user_id"] == "u1"
    assert body["status"] == "created"
    assert body["items"] == [{"product_id": "p1", "quantity": 2}]


async def test_create_order_for_unknown_user_returns_404(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_upstream(monkeypatch, _FakeUpstreamTransport(user_service_status=404))

    response = await client.post(
        "/orders", json={"user_id": "nobody", "items": [{"product_id": "p1", "quantity": 1}]}
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_create_order_when_user_service_unreachable_returns_502(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_upstream(monkeypatch, _FakeUpstreamTransport(raise_connection_error_for="/users/"))

    response = await client.post(
        "/orders", json={"user_id": "u1", "items": [{"product_id": "p1", "quantity": 1}]}
    )

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "UPSTREAM_SERVICE_ERROR"


async def test_create_order_succeeds_even_if_notification_service_is_down(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Notification failures are best-effort (see orders.py) — the order
    itself must still be created.
    """
    _patch_upstream(
        monkeypatch, _FakeUpstreamTransport(raise_connection_error_for="/notifications/")
    )

    response = await client.post(
        "/orders", json={"user_id": "u1", "items": [{"product_id": "p1", "quantity": 1}]}
    )

    assert response.status_code == 201


async def test_get_order(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_upstream(monkeypatch, _FakeUpstreamTransport())
    create_response = await client.post(
        "/orders", json={"user_id": "u1", "items": [{"product_id": "p1", "quantity": 1}]}
    )
    order_id = create_response.json()["order_id"]

    response = await client.get(f"/orders/{order_id}")

    assert response.status_code == 200
    assert response.json()["order_id"] == order_id


async def test_get_unknown_order_returns_404(client: AsyncClient) -> None:
    response = await client.get("/orders/does-not-exist")

    assert response.status_code == 404


async def test_order_history_filters_by_user(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_upstream(monkeypatch, _FakeUpstreamTransport())
    await client.post(
        "/orders", json={"user_id": "u1", "items": [{"product_id": "p1", "quantity": 1}]}
    )
    await client.post(
        "/orders", json={"user_id": "u2", "items": [{"product_id": "p2", "quantity": 1}]}
    )

    response = await client.get("/users/u1/orders")

    orders = response.json()
    assert len(orders) == 1
    assert orders[0]["user_id"] == "u1"


async def test_create_order_rejects_empty_items(client: AsyncClient) -> None:
    response = await client.post("/orders", json={"user_id": "u1", "items": []})

    assert response.status_code == 422


async def test_chaos_inject_forces_http_500(client: AsyncClient) -> None:
    inject_response = await client.post("/__chaos/inject", json={"fault_type": "http_500"})
    assert inject_response.status_code == 201

    response = await client.get("/orders/anything")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "CHAOS_INJECTED_FAILURE"

    health_response = await client.get("/health")
    assert health_response.status_code == 200

    await client.delete("/__chaos/inject")


async def test_chaos_random_failure_is_probabilistic(client: AsyncClient) -> None:
    """probability=1.0 must fail every request; probability=0.0 must
    fail none — the two ends of the range are deterministic even though
    the fault type is called "random".
    """
    await client.post("/__chaos/inject", json={"fault_type": "random_failure", "probability": 1.0})
    always_fails = await client.get("/orders/anything")
    assert always_fails.status_code == 500

    await client.post("/__chaos/inject", json={"fault_type": "random_failure", "probability": 0.0})
    never_fails = await client.get("/orders/anything")
    assert never_fails.status_code == 404  # reaches the real handler, which 404s

    await client.delete("/__chaos/inject")


async def test_chaos_timeout_delays_response(client: AsyncClient) -> None:
    await client.post("/__chaos/inject", json={"fault_type": "timeout", "timeout_seconds": 1})

    start = time.monotonic()
    response = await client.get("/orders/anything")
    elapsed = time.monotonic() - start

    assert elapsed >= 1.0
    assert response.status_code == 404  # the request eventually completes normally

    await client.delete("/__chaos/inject")
