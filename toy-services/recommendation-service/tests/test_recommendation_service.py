"""Tests for recommendation-service."""

import os
import time

os.environ.setdefault("CHAOS_MODE", "true")
os.environ.setdefault("ENVIRONMENT", "ci")

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from recommendation_service.main import create_app  # noqa: E402


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["service"] == "recommendation-service"


async def test_recommendations_are_returned_for_any_user(client: AsyncClient) -> None:
    response = await client.get("/users/some-user/recommendations")

    assert response.status_code == 200
    products = response.json()
    assert len(products) == 4
    assert all("product_id" in p and "category" in p for p in products)


async def test_recommendations_are_deterministic(client: AsyncClient) -> None:
    """The same user_id must produce the exact same recommendations on
    every call — this is the property that makes the service usable for
    reproducible incident-investigation scenarios later.
    """
    first = await client.get("/users/repeat-user/recommendations")
    second = await client.get("/users/repeat-user/recommendations")

    assert first.json() == second.json()


async def test_different_users_can_get_different_recommendations(client: AsyncClient) -> None:
    a = await client.get("/users/user-a/recommendations")
    b = await client.get("/users/user-b-totally-different/recommendations")

    # Not a strict guarantee for every possible pair (small catalog, 8
    # items), but true for this specific pair — a useful sanity check
    # that recommendations aren't just a hardcoded constant list.
    assert a.json() != b.json()


async def test_recording_history_boosts_that_category(client: AsyncClient) -> None:
    user_id = "history-test-user"
    baseline = await client.get(f"/users/{user_id}/recommendations")
    baseline_categories = [p["category"] for p in baseline.json()]

    # Record a lot of interest in furniture specifically.
    for product_id in ("p3", "p4", "p7"):
        record_response = await client.post(
            f"/users/{user_id}/recommendations/history", json={"product_id": product_id}
        )
        assert record_response.status_code == 201

    updated = await client.get(f"/users/{user_id}/recommendations")
    updated_categories = [p["category"] for p in updated.json()]

    # Furniture items should now be ranked no worse than before, and the
    # top recommendation should be a furniture item given three
    # furniture views were just recorded.
    assert updated_categories[0] == "furniture"
    assert baseline_categories != updated_categories or baseline_categories[0] == "furniture"


async def test_get_history_returns_recorded_entries(client: AsyncClient) -> None:
    user_id = "history-list-user"
    await client.post(
        f"/users/{user_id}/recommendations/history", json={"product_id": "p1"}
    )
    await client.post(
        f"/users/{user_id}/recommendations/history", json={"product_id": "p2"}
    )

    response = await client.get(f"/users/{user_id}/recommendations/history")

    entries = response.json()
    assert [e["product_id"] for e in entries] == ["p1", "p2"]


async def test_get_history_empty_for_new_user(client: AsyncClient) -> None:
    response = await client.get("/users/brand-new-user/recommendations/history")

    assert response.status_code == 200
    assert response.json() == []


async def test_record_history_rejects_missing_product_id(client: AsyncClient) -> None:
    response = await client.post("/users/u1/recommendations/history", json={})

    assert response.status_code == 422


async def test_chaos_inject_forces_http_500(client: AsyncClient) -> None:
    inject_response = await client.post("/__chaos/inject", json={"fault_type": "http_500"})
    assert inject_response.status_code == 201

    response = await client.get("/users/u1/recommendations")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "CHAOS_INJECTED_FAILURE"

    health_response = await client.get("/health")
    assert health_response.status_code == 200

    await client.delete("/__chaos/inject")


async def test_chaos_inject_adds_latency(client: AsyncClient) -> None:
    await client.post("/__chaos/inject", json={"fault_type": "latency", "latency_ms": 150})

    start = time.monotonic()
    response = await client.get("/users/u1/recommendations")
    elapsed = time.monotonic() - start

    assert response.status_code == 200
    assert elapsed >= 0.15

    await client.delete("/__chaos/inject")
