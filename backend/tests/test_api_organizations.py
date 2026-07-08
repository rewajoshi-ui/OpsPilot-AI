"""API tests for Organization Management."""

import uuid

from httpx import AsyncClient


async def test_create_organization(db_client: AsyncClient) -> None:
    response = await db_client.post("/api/v1/organizations", json={"name": "Acme Corp"})

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Acme Corp"
    assert "id" in body


async def test_create_duplicate_name_returns_conflict(db_client: AsyncClient) -> None:
    await db_client.post("/api/v1/organizations", json={"name": "Initech"})

    response = await db_client.post("/api/v1/organizations", json={"name": "Initech"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


async def test_get_organization(db_client: AsyncClient) -> None:
    create_response = await db_client.post("/api/v1/organizations", json={"name": "Hooli"})
    org_id = create_response.json()["id"]

    response = await db_client.get(f"/api/v1/organizations/{org_id}")

    assert response.status_code == 200
    assert response.json()["name"] == "Hooli"


async def test_get_unknown_organization_returns_404(db_client: AsyncClient) -> None:
    response = await db_client.get(f"/api/v1/organizations/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_list_organizations(db_client: AsyncClient) -> None:
    await db_client.post("/api/v1/organizations", json={"name": "Org One"})
    await db_client.post("/api/v1/organizations", json={"name": "Org Two"})

    response = await db_client.get("/api/v1/organizations")

    assert response.status_code == 200
    names = {org["name"] for org in response.json()}
    assert {"Org One", "Org Two"}.issubset(names)


async def test_update_organization_name(db_client: AsyncClient) -> None:
    create_response = await db_client.post("/api/v1/organizations", json={"name": "Old Name"})
    org_id = create_response.json()["id"]

    response = await db_client.patch(f"/api/v1/organizations/{org_id}", json={"name": "New Name"})

    assert response.status_code == 200
    assert response.json()["name"] == "New Name"


async def test_delete_organization(db_client: AsyncClient) -> None:
    create_response = await db_client.post("/api/v1/organizations", json={"name": "Temp Org"})
    org_id = create_response.json()["id"]

    delete_response = await db_client.delete(f"/api/v1/organizations/{org_id}")
    get_response = await db_client.get(f"/api/v1/organizations/{org_id}")

    assert delete_response.status_code == 204
    assert get_response.status_code == 404


async def test_create_organization_rejects_blank_name(db_client: AsyncClient) -> None:
    response = await db_client.post("/api/v1/organizations", json={"name": ""})

    assert response.status_code == 422
