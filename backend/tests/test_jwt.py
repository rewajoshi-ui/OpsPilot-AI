"""Unit tests for core/jwt.py. No database needed."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt as pyjwt
import pytest

from opspilot.core.config import get_settings
from opspilot.core.exceptions import InvalidTokenError
from opspilot.core.jwt import (
    ALGORITHM,
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    decode_token,
)

USER_ID = uuid.uuid4()
EMAIL = "priya@example.com"
ROLE = "engineer"


def test_create_access_token_has_expected_claims() -> None:
    settings = get_settings()
    token = create_access_token(user_id=USER_ID, email=EMAIL, role=ROLE, settings=settings)

    payload = decode_token(token, settings=settings)

    assert payload.sub == str(USER_ID)
    assert payload.email == EMAIL
    assert payload.role == ROLE
    assert payload.type == TokenType.ACCESS


def test_create_refresh_token_has_expected_claims() -> None:
    settings = get_settings()
    token = create_refresh_token(user_id=USER_ID, email=EMAIL, role=ROLE, settings=settings)

    payload = decode_token(token, settings=settings)

    assert payload.sub == str(USER_ID)
    assert payload.email == EMAIL
    assert payload.role == ROLE
    assert payload.type == TokenType.REFRESH


def test_decode_token_rejects_expired_token() -> None:
    settings = get_settings()
    expired_claims = {
        "sub": str(USER_ID),
        "email": EMAIL,
        "role": ROLE,
        "exp": datetime.now(UTC) - timedelta(minutes=1),
        "type": TokenType.ACCESS.value,
    }
    expired_token = pyjwt.encode(expired_claims, settings.jwt_secret_key, algorithm=ALGORITHM)

    with pytest.raises(InvalidTokenError):
        decode_token(expired_token, settings=settings)


def test_decode_token_rejects_malformed_token() -> None:
    settings = get_settings()

    with pytest.raises(InvalidTokenError):
        decode_token("this-is-not-a-jwt", settings=settings)


def test_decode_token_rejects_wrong_signature() -> None:
    settings = get_settings()
    token = create_access_token(user_id=USER_ID, email=EMAIL, role=ROLE, settings=settings)
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")

    with pytest.raises(InvalidTokenError):
        decode_token(tampered, settings=settings)


def test_decode_refresh_token_accepts_a_real_refresh_token() -> None:
    settings = get_settings()
    token = create_refresh_token(user_id=USER_ID, email=EMAIL, role=ROLE, settings=settings)

    payload = decode_refresh_token(token, settings=settings)

    assert payload.type == TokenType.REFRESH


def test_decode_refresh_token_rejects_an_access_token() -> None:
    settings = get_settings()
    access_token = create_access_token(user_id=USER_ID, email=EMAIL, role=ROLE, settings=settings)

    with pytest.raises(InvalidTokenError):
        decode_refresh_token(access_token, settings=settings)
