"""Service Registry business logic.

Class is named `ServiceRegistryService`, not `ServiceService` — partly
for readability, partly to avoid the confusing echo of this module living
inside the `services/` (business-logic) package while managing the
`Service` (toy-microservice-registry) entity.
"""

import uuid

from opspilot.core.exceptions import NotFoundError
from opspilot.domain.models.project import Service
from opspilot.repositories.project import ProjectRepository, ServiceRepository
from opspilot.schemas.service import ServiceCreate, ServiceUpdate


class ServiceRegistryService:
    def __init__(self, services: ServiceRepository, projects: ProjectRepository) -> None:
        self._services = services
        self._projects = projects

    async def create(self, project_id: uuid.UUID, data: ServiceCreate) -> Service:
        project = await self._projects.get_by_id(project_id)
        if project is None:
            raise NotFoundError(f"Project {project_id} not found.")

        service = Service(project_id=project_id, name=data.name, description=data.description)
        self._services.add(service)
        await self._services.commit()
        await self._services.refresh(service)
        return service

    async def get(self, service_id: uuid.UUID) -> Service:
        service = await self._services.get_by_id(service_id)
        if service is None:
            raise NotFoundError(f"Service {service_id} not found.")
        return service

    async def list_by_project(self, project_id: uuid.UUID) -> list[Service]:
        return await self._services.list_by_project(project_id)

    async def update(self, service_id: uuid.UUID, data: ServiceUpdate) -> Service:
        service = await self.get(service_id)

        if data.name is not None:
            service.name = data.name
        if data.description is not None:
            service.description = data.description

        await self._services.commit()
        await self._services.refresh(service)
        return service

    async def delete(self, service_id: uuid.UUID) -> None:
        service = await self.get(service_id)
        self._services.soft_delete(service)
        await self._services.commit()
