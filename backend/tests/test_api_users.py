"""API tests for User Management."""

import uuid

from httpx import AsyncClient


async def _create_org(client: AsyncClient, name: str = "Acme Corp") -> str:
    response = await client.post("/api/v1/organizations", json={"name": name})
    return str(response.json()["id"])


async def test_create_user(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)

    response = await db_client.post(
        f"/api/v1/organizations/{org_id}/users",
        json={"email": "priya@example.com", "password": "correct-horse-battery"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "priya@example.com"
    assert body["role"] == "engineer"
    assert "password" not in body
    assert "hashed_password" not in body


async def test_create_user_under_unknown_org_returns_404(db_client: AsyncClient) -> None:
    response = await db_client.post(
        f"/api/v1/organizations/{uuid.uuid4()}/users",
        json={"email": "meera@example.com", "password": "correct-horse-battery"},
    )

    assert response.status_code == 404


async def test_duplicate_email_in_same_org_returns_conflict(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)
    payload = {"email": "arjun@example.com", "password": "correct-horse-battery"}

    await db_client.post(f"/api/v1/organizations/{org_id}/users", json=payload)
    response = await db_client.post(f"/api/v1/organizations/{org_id}/users", json=payload)

    assert response.status_code == 409


async def test_same_email_allowed_in_different_orgs(db_client: AsyncClient) -> None:
    org_a = await _create_org(db_client, name="Org A")
    org_b = await _create_org(db_client, name="Org B")
    payload = {"email": "shared@example.com", "password": "correct-horse-battery"}

    response_a = await db_client.post(f"/api/v1/organizations/{org_a}/users", json=payload)
    response_b = await db_client.post(f"/api/v1/organizations/{org_b}/users", json=payload)

    assert response_a.status_code == 201
    assert response_b.status_code == 201


async def test_get_user_from_wrong_org_returns_404(db_client: AsyncClient) -> None:
    org_a = await _create_org(db_client, name="Org A")
    org_b = await _create_org(db_client, name="Org B")
    create_response = await db_client.post(
        f"/api/v1/organizations/{org_a}/users",
        json={"email": "priya@example.com", "password": "correct-horse-battery"},
    )
    user_id = create_response.json()["id"]

    response = await db_client.get(f"/api/v1/organizations/{org_b}/users/{user_id}")

    assert response.status_code == 404


async def test_list_users_paginated(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)
    for i in range(3):
        await db_client.post(
            f"/api/v1/organizations/{org_id}/users",
            json={"email": f"user{i}@example.com", "password": "correct-horse-battery"},
        )

    first_page = await db_client.get(f"/api/v1/organizations/{org_id}/users?limit=2")

    assert first_page.status_code == 200
    body = first_page.json()
    assert len(body["items"]) == 2
    assert body["has_more"] is True
    assert body["next_cursor"] is not None


async def test_list_users_filters_by_role(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)
    await db_client.post(
        f"/api/v1/organizations/{org_id}/users",
        json={"email": "admin@example.com", "password": "correct-horse-battery", "role": "admin"},
    )
    await db_client.post(
        f"/api/v1/organizations/{org_id}/users",
        json={"email": "eng@example.com", "password": "correct-horse-battery", "role": "engineer"},
    )

    response = await db_client.get(f"/api/v1/organizations/{org_id}/users?role=admin")

    body = response.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["email"] == "admin@example.com"


async def test_update_user_role(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)
    create_response = await db_client.post(
        f"/api/v1/organizations/{org_id}/users",
        json={"email": "meera@example.com", "password": "correct-horse-battery"},
    )
    user_id = create_response.json()["id"]

    response = await db_client.patch(
        f"/api/v1/organizations/{org_id}/users/{user_id}", json={"role": "admin"}
    )

    assert response.status_code == 200
    assert response.json()["role"] == "admin"


async def test_delete_user_is_soft_delete(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)
    create_response = await db_client.post(
        f"/api/v1/organizations/{org_id}/users",
        json={"email": "temp@example.com", "password": "correct-horse-battery"},
    )
    user_id = create_response.json()["id"]

    delete_response = await db_client.delete(f"/api/v1/organizations/{org_id}/users/{user_id}")
    get_response = await db_client.get(f"/api/v1/organizations/{org_id}/users/{user_id}")

    assert delete_response.status_code == 204
    assert get_response.status_code == 404
