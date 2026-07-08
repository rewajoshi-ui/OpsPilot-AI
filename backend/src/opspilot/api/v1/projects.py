"""Project Management endpoints.

Create and list are nested under an organization (a project is always
created *in* an organization); get/update/delete address a project
directly by its own id, since a project id is already globally unique
and callers holding one don't need to know its org_id too.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from opspilot.api.v1.dependencies import get_project_service
from opspilot.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from opspilot.services.project_service import ProjectService

router = APIRouter(tags=["projects"])

Service = Annotated[ProjectService, Depends(get_project_service)]


@router.post(
    "/organizations/{organization_id}/projects",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_project(
    organization_id: uuid.UUID, data: ProjectCreate, service: Service
) -> ProjectRead:
    project = await service.create(organization_id, data)
    return ProjectRead.model_validate(project)


@router.get("/organizations/{organization_id}/projects", response_model=list[ProjectRead])
async def list_projects(organization_id: uuid.UUID, service: Service) -> list[ProjectRead]:
    projects = await service.list_by_org(organization_id)
    return [ProjectRead.model_validate(p) for p in projects]


@router.get("/projects/{project_id}", response_model=ProjectRead)
async def get_project(project_id: uuid.UUID, service: Service) -> ProjectRead:
    project = await service.get(project_id)
    return ProjectRead.model_validate(project)


@router.patch("/projects/{project_id}", response_model=ProjectRead)
async def update_project(
    project_id: uuid.UUID, data: ProjectUpdate, service: Service
) -> ProjectRead:
    project = await service.update(project_id, data)
    return ProjectRead.model_validate(project)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: uuid.UUID, service: Service) -> None:
    await service.delete(project_id)
