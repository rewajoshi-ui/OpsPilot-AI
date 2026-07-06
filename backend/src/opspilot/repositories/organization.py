"""Repository for Organization."""

from sqlalchemy import select

from opspilot.domain.models.organization import Organization
from opspilot.repositories.base import BaseRepository


class OrganizationRepository(BaseRepository[Organization]):
    model = Organization

    async def get_by_name(self, name: str) -> Organization | None:
        stmt = select(Organization).where(Organization.name == name)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
