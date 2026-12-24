"""Session-backed login, refresh, current user and logout."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from opspilot.api.v1.dependencies import get_authentication_service
from opspilot.api.v1.permissions import CurrentUser, Token
from opspilot.core.config import Settings, get_settings
from opspilot.schemas.auth import LoginRequest, LoginResponse, RefreshRequest, RefreshResponse
from opspilot.schemas.user import UserRead
from opspilot.services.authentication_service import AuthenticationService

router = APIRouter(prefix="/auth", tags=["authentication"])
Service = Annotated[AuthenticationService, Depends(get_authentication_service)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post("/login", response_model=LoginResponse)
async def login(data: LoginRequest, service: Service, settings: SettingsDep) -> LoginResponse:
    access, refresh, user = await service.login(data.email, data.password, data.org_id, settings)
    return LoginResponse(
        access_token=access, refresh_token=refresh, user=UserRead.model_validate(user)
    )


@router.post("/refresh", response_model=RefreshResponse)
async def refresh(data: RefreshRequest, service: Service, settings: SettingsDep) -> RefreshResponse:
    access, refresh = await service.refresh(data.refresh_token, settings)
    return RefreshResponse(access_token=access, refresh_token=refresh)


@router.get("/me", response_model=UserRead)
async def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(token: Token, service: Service, settings: SettingsDep) -> None:
    await service.logout(token, settings)
