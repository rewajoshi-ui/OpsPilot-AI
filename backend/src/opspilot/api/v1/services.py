"""Service Registry endpoints.

Same shape as projects.py: create/list nested under the owning project,
get/update/delete addressed directly by the service's own id.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from opspilot.api.v1.dependencies import get_service_registry_service
from opspilot.schemas.service import ServiceCreate, ServiceRead, ServiceUpdate
from opspilot.services.service_registry_service import ServiceRegistryService

router = APIRouter(tags=["services"])

Service = Annotated[ServiceRegistryService, Depends(get_service_registry_service)]


@router.post(
    "/projects/{project_id}/services",
    response_model=ServiceRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_service(
    project_id: uuid.UUID, data: ServiceCreate, service: Service
) -> ServiceRead:
    created = await service.create(project_id, data)
    return ServiceRead.model_validate(created)


@router.get("/projects/{project_id}/services", response_model=list[ServiceRead])
async def list_services(project_id: uuid.UUID, service: Service) -> list[ServiceRead]:
    services = await service.list_by_project(project_id)
    return [ServiceRead.model_validate(s) for s in services]


@router.get("/services/{service_id}", response_model=ServiceRead)
async def get_service(service_id: uuid.UUID, service: Service) -> ServiceRead:
    found = await service.get(service_id)
    return ServiceRead.model_validate(found)


@router.patch("/services/{service_id}", response_model=ServiceRead)
async def update_service(
    service_id: uuid.UUID, data: ServiceUpdate, service: Service
) -> ServiceRead:
    updated = await service.update(service_id, data)
    return ServiceRead.model_validate(updated)


@router.delete("/services/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service(service_id: uuid.UUID, service: Service) -> None:
    await service.delete(service_id)
