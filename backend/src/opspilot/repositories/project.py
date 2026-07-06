"""Repositories for Project and Service.

Grouped in one file since they're small and always queried together in
practice (a service belongs to a project belongs to an org) — splitting
them into two nearly-empty files would add navigation overhead for no
real benefit.
"""

import uuid

from sqlalchemy import select

from opspilot.domain.models.project import Project, Service
from opspilot.repositories.base import BaseRepository, SoftDeleteRepositoryMixin


class ProjectRepository(BaseRepository[Project], SoftDeleteRepositoryMixin[Project]):
    model = Project

    async def list_by_org(self, org_id: uuid.UUID) -> list[Project]:
        stmt = select(Project).where(Project.org_id == org_id, Project.deleted_at.is_(None))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())


class ServiceRepository(BaseRepository[Service], SoftDeleteRepositoryMixin[Service]):
    model = Service

    async def list_by_project(self, project_id: uuid.UUID) -> list[Service]:
        stmt = select(Service).where(
            Service.project_id == project_id, Service.deleted_at.is_(None)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
