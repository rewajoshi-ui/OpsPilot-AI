"""Tests for notification-service.

Unlike the other services, notification-service's business behavior is
asynchronous (queue -> background worker -> delivered), so several tests
here poll briefly for the status to change rather than asserting
immediately after the request returns.
"""

import asyncio
import os

os.environ.setdefault("CHAOS_MODE", "true")
os.environ.setdefault("ENVIRONMENT", "ci")

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from notification_service.main import create_app  # noqa: E402
from notification_service.notifications import resume_worker  # noqa: E402


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    # The worker task only runs while `app`'s lifespan is active; a plain
    # ASGITransport doesn't drive lifespan (see backend's equivalent
    # conftest.py note), so the queue would never drain during these
    # tests without starting the worker explicitly here.
    worker_task = asyncio.create_task(_run_worker())
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as async_client:
            yield async_client
    finally:
        worker_task.cancel()


async def _run_worker() -> None:
    from notification_service.notifications import worker_loop

    await worker_loop()


async def _wait_until_not_queued(
    client: AsyncClient, notification_id: str, *, timeout: float = 2.0
) -> dict[str, object]:
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        response = await client.get(f"/notifications/{notification_id}")
        body = response.json()
        if body["status"] != "queued":
            return body
        await asyncio.sleep(0.05)
    raise AssertionError(f"Notification {notification_id} was still queued after {timeout}s")


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["service"] == "notification-service"


async def test_send_email_returns_queued_notification(client: AsyncClient) -> None:
    response = await client.post(
        "/notifications/email",
        json={"to": "priya@example.com", "subject": "Hi", "body": "Hello there"},
    )

    assert response.status_code == 202
    body = response.json()
    assert body["channel"] == "email"
    assert body["status"] == "queued"
    assert body["notification_id"].startswith("ntf_")


async def test_send_sms_returns_queued_notification(client: AsyncClient) -> None:
    response = await client.post("/notifications/sms", json={"to": "+911234567890", "body": "Hi"})

    assert response.status_code == 202
    assert response.json()["channel"] == "sms"


async def test_email_eventually_gets_delivered(client: AsyncClient) -> None:
    resume_worker()
    create_response = await client.post(
        "/notifications/email", json={"to": "a@example.com", "subject": "s", "body": "b"}
    )
    notification_id = create_response.json()["notification_id"]

    final = await _wait_until_not_queued(client, notification_id)

    assert final["status"] in ("sent", "failed")


async def test_get_unknown_notification_returns_404(client: AsyncClient) -> None:
    response = await client.get("/notifications/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_send_email_rejects_missing_fields(client: AsyncClient) -> None:
    response = await client.post("/notifications/email", json={"to": "a@example.com"})

    assert response.status_code == 422


async def test_chaos_inject_forces_http_500(client: AsyncClient) -> None:
    inject_response = await client.post("/__chaos/inject", json={"fault_type": "http_500"})
    assert inject_response.status_code == 201

    response = await client.post(
        "/notifications/email", json={"to": "a@example.com", "subject": "s", "body": "b"}
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "CHAOS_INJECTED_FAILURE"

    health_response = await client.get("/health")
    assert health_response.status_code == 200

    await client.delete("/__chaos/inject")


async def test_chaos_status_reflects_active_fault(client: AsyncClient) -> None:
    await client.post("/__chaos/inject", json={"fault_type": "random_failure", "probability": 1.0})

    status_response = await client.get("/__chaos/status")

    body = status_response.json()
    assert body["active"] is True
    assert body["fault_type"] == "random_failure"
    assert body["expires_in_seconds"] > 0

    await client.delete("/__chaos/inject")
