"""Default-deny management operations; role and tenant are read from DB."""

import uuid
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from opspilot.api.v1.dependencies import (
    get_authentication_service,
    get_project_repository,
    get_service_repository,
)
from opspilot.core.config import Settings, get_settings
from opspilot.core.exceptions import ForbiddenError, InvalidTokenError, NotFoundError
from opspilot.domain.models.enums import UserRole
from opspilot.domain.models.user import User
from opspilot.repositories.project import ProjectRepository, ServiceRepository
from opspilot.services.authentication_service import AuthenticationService

bearer = HTTPBearer(auto_error=False)


def bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    if credentials is None:
        raise InvalidTokenError("Missing bearer token.")
    return credentials.credentials


Token = Annotated[str, Depends(bearer_token)]


async def get_current_user(
    token: Token,
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    return await service.current_user(token, settings)


CurrentUser = Annotated[User, Depends(get_current_user)]


async def authorize_management(
    request: Request,
    user: CurrentUser,
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    services: Annotated[ServiceRepository, Depends(get_service_repository)],
) -> User:
    params = request.path_params
    if not params and request.method == "POST":
        raise ForbiddenError("Organization provisioning requires the local operator CLI.")
    if request.method not in ("GET", "HEAD") and user.role != UserRole.ADMIN:
        raise ForbiddenError("Administrator permission required.")
    try:
        if "organization_id" in params:
            if uuid.UUID(str(params["organization_id"])) != user.org_id:
                raise NotFoundError("Resource not found.")
        elif "project_id" in params or "service_id" in params:
            if "service_id" in params:
                service = await services.get_by_id(uuid.UUID(str(params["service_id"])))
                if service is None:
                    raise NotFoundError("Resource not found.")
                project_id = service.project_id
            else:
                project_id = uuid.UUID(str(params["project_id"]))
            project = await projects.get_by_id(project_id)
            if project is None or project.org_id != user.org_id:
                raise NotFoundError("Resource not found.")
    except ValueError as exc:
        raise NotFoundError("Resource not found.") from exc
    return user


ManagementUser = Annotated[User, Depends(authorize_management)]
