"""Organization Management business logic.

Organizations have no `deleted_at` in Phase 2's schema — deleting one is
a real, hard delete (cascading to everything under it), unlike Project/
Service/User which are soft-deleted. That's a property of the schema,
not a choice made here.
"""

import uuid

from opspilot.core.exceptions import ConflictError, NotFoundError
from opspilot.domain.models.organization import Organization
from opspilot.repositories.organization import OrganizationRepository
from opspilot.schemas.organization import OrganizationCreate, OrganizationUpdate


class OrganizationService:
    def __init__(self, organizations: OrganizationRepository) -> None:
        self._organizations = organizations

    async def create(self, data: OrganizationCreate) -> Organization:
        existing = await self._organizations.get_by_name(data.name)
        if existing is not None:
            raise ConflictError(f"An organization named '{data.name}' already exists.")

        organization = Organization(name=data.name)
        self._organizations.add(organization)
        await self._organizations.commit()
        await self._organizations.refresh(organization)
        return organization

    async def get(self, organization_id: uuid.UUID) -> Organization:
        organization = await self._organizations.get_by_id(organization_id)
        if organization is None:
            raise NotFoundError(f"Organization {organization_id} not found.")
        return organization

    async def list_all(self) -> list[Organization]:
        return await self._organizations.list_all()

    async def update(self, organization_id: uuid.UUID, data: OrganizationUpdate) -> Organization:
        organization = await self.get(organization_id)

        if data.name is not None and data.name != organization.name:
            existing = await self._organizations.get_by_name(data.name)
            if existing is not None and existing.id != organization_id:
                raise ConflictError(f"An organization named '{data.name}' already exists.")
            organization.name = data.name

        await self._organizations.commit()
        await self._organizations.refresh(organization)
        return organization

    async def delete(self, organization_id: uuid.UUID) -> None:
        organization = await self.get(organization_id)
        await self._organizations.delete(organization)
        await self._organizations.commit()
