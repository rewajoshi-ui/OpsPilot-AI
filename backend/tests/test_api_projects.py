"""API tests for Project Management."""

import uuid

from httpx import AsyncClient


async def _create_org(client: AsyncClient, name: str = "Acme Corp") -> str:
    response = await client.post("/api/v1/organizations", json={"name": name})
    return str(response.json()["id"])


async def test_create_project(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)

    response = await db_client.post(
        f"/api/v1/organizations/{org_id}/projects", json={"name": "Platform"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Platform"
    assert body["org_id"] == org_id


async def test_create_project_under_unknown_org_returns_404(db_client: AsyncClient) -> None:
    response = await db_client.post(
        f"/api/v1/organizations/{uuid.uuid4()}/projects", json={"name": "Platform"}
    )

    assert response.status_code == 404


async def test_get_project(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)
    create_response = await db_client.post(
        f"/api/v1/organizations/{org_id}/projects", json={"name": "Growth"}
    )
    project_id = create_response.json()["id"]

    response = await db_client.get(f"/api/v1/projects/{project_id}")

    assert response.status_code == 200
    assert response.json()["name"] == "Growth"


async def test_list_projects_by_org(db_client: AsyncClient) -> None:
    org_a = await _create_org(db_client, name="Org A")
    org_b = await _create_org(db_client, name="Org B")
    await db_client.post(f"/api/v1/organizations/{org_a}/projects", json={"name": "Alpha"})
    await db_client.post(f"/api/v1/organizations/{org_b}/projects", json={"name": "Beta"})

    response = await db_client.get(f"/api/v1/organizations/{org_a}/projects")

    names = [p["name"] for p in response.json()]
    assert names == ["Alpha"]


async def test_update_project_name(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)
    create_response = await db_client.post(
        f"/api/v1/organizations/{org_id}/projects", json={"name": "Old"}
    )
    project_id = create_response.json()["id"]

    response = await db_client.patch(f"/api/v1/projects/{project_id}", json={"name": "New"})

    assert response.status_code == 200
    assert response.json()["name"] == "New"


async def test_update_project_cannot_change_org_id(db_client: AsyncClient) -> None:
    """`ProjectUpdate` has no `org_id` field at all — this documents that
    an unexpected `org_id` in the request body is simply ignored, not
    applied. See schemas/project.py's module docstring.
    """
    org_id = await _create_org(db_client)
    create_response = await db_client.post(
        f"/api/v1/organizations/{org_id}/projects", json={"name": "Immutable Org"}
    )
    project_id = create_response.json()["id"]

    response = await db_client.patch(
        f"/api/v1/projects/{project_id}", json={"org_id": str(uuid.uuid4())}
    )

    assert response.status_code == 200
    assert response.json()["org_id"] == org_id


async def test_delete_project_is_soft_delete(db_client: AsyncClient) -> None:
    org_id = await _create_org(db_client)
    create_response = await db_client.post(
        f"/api/v1/organizations/{org_id}/projects", json={"name": "Temp"}
    )
    project_id = create_response.json()["id"]

    delete_response = await db_client.delete(f"/api/v1/projects/{project_id}")
    get_response = await db_client.get(f"/api/v1/projects/{project_id}")

    assert delete_response.status_code == 204
    assert get_response.status_code == 404
