"""Authentication endpoints.

Scope, deliberately: `POST /auth/login` only. No JWT issuance, no
sessions, no refresh, no logout — those are later Authentication
milestones, once there's a token to issue and revoke.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from opspilot.api.v1.dependencies import get_authentication_service
from opspilot.schemas.auth import LoginRequest, LoginResponse
from opspilot.schemas.user import UserRead
from opspilot.services.authentication_service import AuthenticationService

router = APIRouter(prefix="/auth", tags=["authentication"])

Service = Annotated[AuthenticationService, Depends(get_authentication_service)]


@router.post("/login", response_model=LoginResponse)
async def login(data: LoginRequest, service: Service) -> LoginResponse:
    user = await service.authenticate(data.email, data.password)
    return LoginResponse(message="Login successful", user=UserRead.model_validate(user))
