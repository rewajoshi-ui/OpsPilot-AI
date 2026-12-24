"""JWT creation and validation.

Deliberately separate from `AuthenticationService` (which only verifies
credentials — see services/authentication_service.py) and from
`core/security.py` (password hashing). This module knows nothing about
passwords, users, or the database: it takes primitive claim values in,
and returns either a token string or a validated payload.

Configuration is read from the existing `Settings` fields
(`jwt_secret_key`, `jwt_access_token_expire_minutes`,
`jwt_refresh_token_expire_days`) — nothing new is added to config.py.
"""

import uuid
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import jwt
from pydantic import BaseModel, ValidationError

from opspilot.core.config import Settings
from opspilot.core.exceptions import InvalidTokenError

ALGORITHM = "HS256"


class TokenType(StrEnum):
    ACCESS = "access"
    REFRESH = "refresh"


class TokenPayload(BaseModel):
    """The decoded, validated contents of a token.

    Deliberately minimal — exactly the claims listed in this milestone's
    scope, no more: `sub` (user id), `email`, `role`, `exp`, `type`.
    """

    sub: str
    email: str
    role: str
    exp: datetime
    type: TokenType
    sid: uuid.UUID | None = None
    jti: uuid.UUID | None = None


def _create_token(
    *,
    user_id: uuid.UUID,
    email: str,
    role: str,
    token_type: TokenType,
    expires_delta: timedelta,
    settings: Settings,
    session_id: uuid.UUID | None = None,
) -> str:
    expires_at = datetime.now(UTC) + expires_delta
    claims = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "exp": expires_at,
        "type": token_type.value,
        "jti": str(uuid.uuid4()),
        **({"sid": str(session_id)} if session_id else {}),
    }
    return jwt.encode(claims, settings.jwt_secret_key, algorithm=ALGORITHM)


def create_access_token(
    *,
    user_id: uuid.UUID,
    email: str,
    role: str,
    settings: Settings,
    session_id: uuid.UUID | None = None,
) -> str:
    return _create_token(
        user_id=user_id,
        email=email,
        role=role,
        token_type=TokenType.ACCESS,
        expires_delta=timedelta(minutes=settings.jwt_access_token_expire_minutes),
        settings=settings,
        session_id=session_id,
    )


def create_refresh_token(
    *,
    user_id: uuid.UUID,
    email: str,
    role: str,
    settings: Settings,
    session_id: uuid.UUID | None = None,
) -> str:
    return _create_token(
        user_id=user_id,
        email=email,
        role=role,
        token_type=TokenType.REFRESH,
        expires_delta=timedelta(days=settings.jwt_refresh_token_expire_days),
        settings=settings,
        session_id=session_id,
    )


def decode_token(token: str, *, settings: Settings) -> TokenPayload:
    """Decode and structurally validate any token (access or refresh).

    Raises `InvalidTokenError` for anything wrong with the token itself
    (expired, malformed, wrong signature, missing claims) — callers never
    see PyJWT's exception types or messages directly.
    """
    try:
        raw_claims = jwt.decode(token, settings.jwt_secret_key, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise InvalidTokenError("Token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError("Token is invalid.") from exc

    try:
        return TokenPayload.model_validate(raw_claims)
    except ValidationError as exc:
        raise InvalidTokenError("Token is invalid.") from exc


def decode_refresh_token(token: str, *, settings: Settings) -> TokenPayload:
    """Decode a token and additionally require it to be a refresh token.

    This is what rejects an access token presented at `/auth/refresh` —
    the token is validly signed and unexpired, but `type` is "access",
    not "refresh", so it's still rejected.
    """
    payload = decode_token(token, settings=settings)
    if payload.type != TokenType.REFRESH:
        raise InvalidTokenError("Expected a refresh token.")
    return payload
