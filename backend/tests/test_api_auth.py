"""API tests for POST /api/v1/auth/login and POST /api/v1/auth/refresh."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt as pyjwt
from httpx import AsyncClient

from opspilot.core.config import get_settings
from opspilot.core.jwt import ALGORITHM, TokenType, decode_token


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
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and body["access_token"]
    assert isinstance(body["refresh_token"], str) and body["refresh_token"]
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


async def test_login_access_token_contains_expected_claims(db_client: AsyncClient) -> None:
    await _create_org_and_user(
        db_client, email="claims@example.com", password="correct-horse-battery"
    )

    response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "claims@example.com", "password": "correct-horse-battery"},
    )

    settings = get_settings()
    payload = decode_token(response.json()["access_token"], settings=settings)

    assert payload.email == "claims@example.com"
    assert payload.role == "engineer"
    assert payload.type == TokenType.ACCESS


async def test_login_refresh_token_contains_expected_claims(db_client: AsyncClient) -> None:
    await _create_org_and_user(
        db_client, email="refreshclaims@example.com", password="correct-horse-battery"
    )

    response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "refreshclaims@example.com", "password": "correct-horse-battery"},
    )

    settings = get_settings()
    payload = decode_token(response.json()["refresh_token"], settings=settings)

    assert payload.email == "refreshclaims@example.com"
    assert payload.type == TokenType.REFRESH


async def test_refresh_endpoint_issues_new_tokens(db_client: AsyncClient) -> None:
    await _create_org_and_user(
        db_client, email="rotate@example.com", password="correct-horse-battery"
    )
    login_response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "rotate@example.com", "password": "correct-horse-battery"},
    )
    original_refresh_token = login_response.json()["refresh_token"]

    response = await db_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": original_refresh_token}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["refresh_token"] != original_refresh_token


async def test_refresh_endpoint_rejects_access_token(db_client: AsyncClient) -> None:
    await _create_org_and_user(
        db_client, email="wrongtype@example.com", password="correct-horse-battery"
    )
    login_response = await db_client.post(
        "/api/v1/auth/login",
        json={"email": "wrongtype@example.com", "password": "correct-horse-battery"},
    )
    access_token = login_response.json()["access_token"]

    response = await db_client.post("/api/v1/auth/refresh", json={"refresh_token": access_token})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


async def test_refresh_endpoint_rejects_expired_refresh_token(db_client: AsyncClient) -> None:
    settings = get_settings()
    expired_token = pyjwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "email": "expired@example.com",
            "role": "engineer",
            "exp": datetime.now(UTC) - timedelta(minutes=1),
            "type": TokenType.REFRESH.value,
        },
        settings.jwt_secret_key,
        algorithm=ALGORITHM,
    )

    response = await db_client.post("/api/v1/auth/refresh", json={"refresh_token": expired_token})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


async def test_refresh_endpoint_rejects_malformed_token(db_client: AsyncClient) -> None:
    response = await db_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": "not-a-real-token"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"
