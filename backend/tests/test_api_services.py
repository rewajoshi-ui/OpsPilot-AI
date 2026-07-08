"""API tests for the Service Registry."""

import uuid

from httpx import AsyncClient


async def _create_project(client: AsyncClient) -> str:
    org_response = await client.post("/api/v1/organizations", json={"name": "Acme Corp"})
    org_id = org_response.json()["id"]
    project_response = await client.post(
        f"/api/v1/organizations/{org_id}/projects", json={"name": "Platform"}
    )
    return str(project_response.json()["id"])


async def test_create_service(db_client: AsyncClient) -> None:
    project_id = await _create_project(db_client)

    response = await db_client.post(
        f"/api/v1/projects/{project_id}/services",
        json={"name": "order-service", "description": "Handles orders"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "order-service"
    assert body["project_id"] == project_id


async def test_create_service_under_unknown_project_returns_404(db_client: AsyncClient) -> None:
    response = await db_client.post(
        f"/api/v1/projects/{uuid.uuid4()}/services", json={"name": "order-service"}
    )

    assert response.status_code == 404


async def test_get_service(db_client: AsyncClient) -> None:
    project_id = await _create_project(db_client)
    create_response = await db_client.post(
        f"/api/v1/projects/{project_id}/services", json={"name": "user-service"}
    )
    service_id = create_response.json()["id"]

    response = await db_client.get(f"/api/v1/services/{service_id}")

    assert response.status_code == 200
    assert response.json()["name"] == "user-service"


async def test_list_services_by_project(db_client: AsyncClient) -> None:
    project_id = await _create_project(db_client)
    await db_client.post(f"/api/v1/projects/{project_id}/services", json={"name": "order-service"})
    await db_client.post(f"/api/v1/projects/{project_id}/services", json={"name": "user-service"})

    response = await db_client.get(f"/api/v1/projects/{project_id}/services")

    names = {s["name"] for s in response.json()}
    assert names == {"order-service", "user-service"}


async def test_update_service_description(db_client: AsyncClient) -> None:
    project_id = await _create_project(db_client)
    create_response = await db_client.post(
        f"/api/v1/projects/{project_id}/services", json={"name": "order-service"}
    )
    service_id = create_response.json()["id"]

    response = await db_client.patch(
        f"/api/v1/services/{service_id}", json={"description": "Now with retries"}
    )

    assert response.status_code == 200
    assert response.json()["description"] == "Now with retries"


async def test_delete_service_is_soft_delete(db_client: AsyncClient) -> None:
    project_id = await _create_project(db_client)
    create_response = await db_client.post(
        f"/api/v1/projects/{project_id}/services", json={"name": "temp-service"}
    )
    service_id = create_response.json()["id"]

    delete_response = await db_client.delete(f"/api/v1/services/{service_id}")
    get_response = await db_client.get(f"/api/v1/services/{service_id}")

    assert delete_response.status_code == 204
    assert get_response.status_code == 404
