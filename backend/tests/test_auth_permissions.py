"""Exercise the real authorization gate and SQL-backed sessions."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot.core.security import hash_password
from opspilot.db.session import get_db_session
from opspilot.domain.models.enums import UserRole
from opspilot.domain.models.organization import Organization
from opspilot.domain.models.user import User
from opspilot.main import create_app


@pytest.fixture
async def strict_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def override() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def accounts(db_session: AsyncSession) -> tuple[Organization, Organization]:
    a, b = Organization(name="Team Alpha"), Organization(name="Team Beta")
    db_session.add_all([a, b])
    await db_session.flush()
    password = hash_password("synthetic-test-password")
    db_session.add_all(
        [
            User(
                org_id=a.id,
                role=UserRole.ADMIN,
                email="admin@example.com",
                hashed_password=password,
            ),
            User(
                org_id=a.id,
                role=UserRole.ENGINEER,
                email="eng@example.com",
                hashed_password=password,
            ),
            User(
                org_id=b.id,
                role=UserRole.ADMIN,
                email="admin@example.com",
                hashed_password=password,
            ),
        ]
    )
    await db_session.commit()
    return a, b


async def login(client: AsyncClient, email: str, org: Organization) -> dict:
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": "synthetic-test-password",
            "org_id": str(org.id),
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_session_rotation_logout_and_tenant_scope(
    strict_client: AsyncClient, db_session: AsyncSession
) -> None:
    a, b = await accounts(db_session)
    assert (await strict_client.get("/api/v1/organizations")).status_code == 401
    ambiguous = await strict_client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@example.com",
            "password": "synthetic-test-password",
        },
    )
    assert ambiguous.status_code == 401
    tokens = await login(strict_client, "admin@example.com", a)
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    own = await strict_client.get("/api/v1/organizations", headers=headers)
    assert own.status_code == 200 and [o["id"] for o in own.json()] == [str(a.id)]
    assert (
        await strict_client.get(f"/api/v1/organizations/{b.id}", headers=headers)
    ).status_code == 404
    assert (
        await strict_client.post("/api/v1/organizations", json={"name": "New"}, headers=headers)
    ).status_code == 403
    assert (await strict_client.get("/api/v1/auth/me", headers=headers)).status_code == 200
    payload = {"refresh_token": tokens["refresh_token"]}
    refreshed = await strict_client.post("/api/v1/auth/refresh", json=payload)
    assert refreshed.status_code == 200, refreshed.text
    assert (await strict_client.post("/api/v1/auth/refresh", json=payload)).status_code == 401
    assert (await strict_client.post("/api/v1/auth/logout", headers=headers)).status_code == 204
    assert (await strict_client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    assert (
        await strict_client.post(
            "/api/v1/auth/refresh",
            json={
                "refresh_token": refreshed.json()["refresh_token"],
            },
        )
    ).status_code == 401


async def test_engineer_cannot_mutate_management_and_cross_tenant(
    strict_client: AsyncClient, db_session: AsyncSession
) -> None:
    a, b = await accounts(db_session)
    tokens = await login(strict_client, "eng@example.com", a)
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    assert (
        await strict_client.get(f"/api/v1/organizations/{a.id}", headers=headers)
    ).status_code == 200
    assert (
        await strict_client.get(f"/api/v1/organizations/{b.id}", headers=headers)
    ).status_code == 404
    assert (
        await strict_client.post(
            f"/api/v1/organizations/{a.id}/projects", headers=headers, json={"name": "Platform"}
        )
    ).status_code == 403
