"""Authentication endpoints.

Scope, deliberately: `POST /auth/login` (now issuing JWTs) and
`POST /auth/refresh`. Still no `get_current_user`, no protected routes,
no RBAC, no logout, no session persistence — those are later
Authentication milestones.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from opspilot.api.v1.dependencies import get_authentication_service
from opspilot.core.config import Settings, get_settings
from opspilot.core.jwt import create_access_token, create_refresh_token, decode_refresh_token
from opspilot.schemas.auth import LoginRequest, LoginResponse, RefreshRequest, RefreshResponse
from opspilot.schemas.user import UserRead
from opspilot.services.authentication_service import AuthenticationService

router = APIRouter(prefix="/auth", tags=["authentication"])

Service = Annotated[AuthenticationService, Depends(get_authentication_service)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post("/login", response_model=LoginResponse)
async def login(data: LoginRequest, service: Service, settings: SettingsDep) -> LoginResponse:
    user = await service.authenticate(data.email, data.password)

    access_token = create_access_token(
        user_id=user.id, email=user.email, role=user.role.value, settings=settings
    )
    refresh_token = create_refresh_token(
        user_id=user.id, email=user.email, role=user.role.value, settings=settings
    )

    return LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=UserRead.model_validate(user),
    )


@router.post("/refresh", response_model=RefreshResponse)
async def refresh(data: RefreshRequest, settings: SettingsDep) -> RefreshResponse:
    """Issue a new access/refresh token pair from a valid refresh token.

    This mints fresh tokens ("rotation" in the sense that a brand new
    refresh token replaces the one presented) but does not — cannot yet
    — revoke the old refresh token: without a persisted session/token
    store (out of scope for this milestone), the old token remains
    technically valid until its own expiry. Real revocation needs a
    stored, checkable session record, which is a later Authentication
    milestone.
    """
    payload = decode_refresh_token(data.refresh_token, settings=settings)
    user_id = uuid.UUID(payload.sub)

    access_token = create_access_token(
        user_id=user_id, email=payload.email, role=payload.role, settings=settings
    )
    new_refresh_token = create_refresh_token(
        user_id=user_id, email=payload.email, role=payload.role, settings=settings
    )

    return RefreshResponse(access_token=access_token, refresh_token=new_refresh_token)
