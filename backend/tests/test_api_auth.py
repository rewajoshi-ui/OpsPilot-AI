"""API tests for POST /api/v1/auth/login."""

from httpx import AsyncClient


async def _create_org_and_user(
    client: AsyncClient,
    *,
    email: str = "priya@example.com",
    password: str = "correct-horse-battery",
) -> None:
    org_response = await client.post("/api/v1/organizations", json={"name": "Acme Corp"})
    org_id = org_response.json()["id"]
    await client.post(
        f"/api/v1/organizations/{org_id}/users",
        json={"email": email, "password": password},
    )


async def test_login_with_correct_credentials_succeeds(db_client: AsyncClient) -> None:
    await _create_org_and_user(
        db_client, email="priya@example.com", password="correct-horse-battery"
    )

    response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "priya@example.com", "password": "correct-horse-battery"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Login successful"
    assert body["user"]["email"] == "priya@example.com"
    assert "password" not in body["user"]
    assert "hashed_password" not in body["user"]


async def test_login_with_wrong_password_returns_401(db_client: AsyncClient) -> None:
    await _create_org_and_user(
        db_client, email="arjun@example.com", password="correct-horse-battery"
    )

    response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "arjun@example.com", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_FAILED"


async def test_login_with_unknown_email_returns_401(db_client: AsyncClient) -> None:
    response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "whatever-it-is"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_FAILED"


async def test_login_error_message_does_not_distinguish_cases(db_client: AsyncClient) -> None:
    """Unknown-email and wrong-password must return the identical message
    — a different message per case would let a caller enumerate emails.
    """
    await _create_org_and_user(
        db_client, email="meera@example.com", password="correct-horse-battery"
    )

    wrong_password_response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "meera@example.com", "password": "wrong-password"},
    )
    unknown_email_response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password"},
    )

    assert (
        wrong_password_response.json()["error"]["message"]
        == unknown_email_response.json()["error"]["message"]
    )


async def test_login_for_soft_deleted_user_returns_401(db_client: AsyncClient) -> None:
    org_response = await db_client.post("/api/v1/organizations", json={"name": "Acme Corp"})
    org_id = org_response.json()["id"]
    create_response = await db_client.post(
        f"/api/v1/organizations/{org_id}/users",
        json={"email": "temp@example.com", "password": "correct-horse-battery"},
    )
    user_id = create_response.json()["id"]

    await db_client.delete(f"/api/v1/organizations/{org_id}/users/{user_id}")

    response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "temp@example.com", "password": "correct-horse-battery"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_FAILED"


async def test_login_rejects_malformed_email(db_client: AsyncClient) -> None:
    response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "not-an-email", "password": "whatever-it-is"},
    )

    assert response.status_code == 422
