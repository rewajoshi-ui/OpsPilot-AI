"""Project Management business logic."""

import uuid

from opspilot.core.exceptions import NotFoundError
from opspilot.domain.models.project import Project
from opspilot.repositories.organization import OrganizationRepository
from opspilot.repositories.project import ProjectRepository
from opspilot.schemas.project import ProjectCreate, ProjectUpdate


class ProjectService:
    def __init__(self, projects: ProjectRepository, organizations: OrganizationRepository) -> None:
        self._projects = projects
        self._organizations = organizations

    async def create(self, org_id: uuid.UUID, data: ProjectCreate) -> Project:
        organization = await self._organizations.get_by_id(org_id)
        if organization is None:
            raise NotFoundError(f"Organization {org_id} not found.")

        project = Project(org_id=org_id, name=data.name)
        self._projects.add(project)
        await self._projects.commit()
        await self._projects.refresh(project)
        return project

    async def get(self, project_id: uuid.UUID) -> Project:
        project = await self._projects.get_by_id(project_id)
        if project is None:
            raise NotFoundError(f"Project {project_id} not found.")
        return project

    async def list_by_org(self, org_id: uuid.UUID) -> list[Project]:
        return await self._projects.list_by_org(org_id)

    async def update(self, project_id: uuid.UUID, data: ProjectUpdate) -> Project:
        project = await self.get(project_id)

        if data.name is not None:
            project.name = data.name

        await self._projects.commit()
        await self._projects.refresh(project)
        return project

    async def delete(self, project_id: uuid.UUID) -> None:
        project = await self.get(project_id)
        self._projects.soft_delete(project)
        await self._projects.commit()
