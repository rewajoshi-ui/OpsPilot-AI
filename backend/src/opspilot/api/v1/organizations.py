"""Organization Management endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from opspilot.api.v1.dependencies import get_organization_service
from opspilot.api.v1.permissions import ManagementUser
from opspilot.schemas.organization import OrganizationCreate, OrganizationRead, OrganizationUpdate
from opspilot.services.organization_service import OrganizationService

router = APIRouter(prefix="/organizations", tags=["organizations"])

OrgService = Annotated[OrganizationService, Depends(get_organization_service)]


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
async def create_organization(data: OrganizationCreate, service: OrgService) -> OrganizationRead:
    organization = await service.create(data)
    return OrganizationRead.model_validate(organization)


@router.get("", response_model=list[OrganizationRead])
async def list_organizations(service: OrgService, user: ManagementUser) -> list[OrganizationRead]:
    organizations = await service.list_all() if user is None else [await service.get(user.org_id)]
    return [OrganizationRead.model_validate(org) for org in organizations]


@router.get("/{organization_id}", response_model=OrganizationRead)
async def get_organization(organization_id: uuid.UUID, service: OrgService) -> OrganizationRead:
    organization = await service.get(organization_id)
    return OrganizationRead.model_validate(organization)


@router.patch("/{organization_id}", response_model=OrganizationRead)
async def update_organization(
    organization_id: uuid.UUID, data: OrganizationUpdate, service: OrgService
) -> OrganizationRead:
    organization = await service.update(organization_id, data)
    return OrganizationRead.model_validate(organization)


@router.delete("/{organization_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_organization(organization_id: uuid.UUID, service: OrgService) -> None:
    await service.delete(organization_id)
