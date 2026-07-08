"""User Management endpoints.

Nested under `/organizations/{organization_id}/users` — a user never
exists independent of an organization, so the URL says so.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from opspilot.api.v1.dependencies import get_user_service
from opspilot.core.pagination import PaginationParams, pagination_params
from opspilot.domain.models.enums import UserRole
from opspilot.schemas.pagination import CursorPage
from opspilot.schemas.user import UserCreate, UserRead, UserUpdate
from opspilot.services.user_service import UserService

router = APIRouter(prefix="/organizations/{organization_id}/users", tags=["users"])

Service = Annotated[UserService, Depends(get_user_service)]
Pagination = Annotated[PaginationParams, Depends(pagination_params)]


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(organization_id: uuid.UUID, data: UserCreate, service: Service) -> UserRead:
    user = await service.create(organization_id, data)
    return UserRead.model_validate(user)


@router.get("", response_model=CursorPage[UserRead])
async def list_users(
    organization_id: uuid.UUID,
    service: Service,
    pagination: Pagination,
    role: Annotated[UserRole | None, Query(description="Filter by role")] = None,
) -> CursorPage[UserRead]:
    page = await service.list_by_org(organization_id, pagination, role=role)
    return CursorPage[UserRead](
        items=[UserRead.model_validate(u) for u in page.items],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


@router.get("/{user_id}", response_model=UserRead)
async def get_user(organization_id: uuid.UUID, user_id: uuid.UUID, service: Service) -> UserRead:
    user = await service.get(organization_id, user_id)
    return UserRead.model_validate(user)


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    organization_id: uuid.UUID, user_id: uuid.UUID, data: UserUpdate, service: Service
) -> UserRead:
    user = await service.update(organization_id, user_id, data)
    return UserRead.model_validate(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(organization_id: uuid.UUID, user_id: uuid.UUID, service: Service) -> None:
    await service.delete(organization_id, user_id)
