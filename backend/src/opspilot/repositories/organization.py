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

    async def list_all(self) -> list[Organization]:
        """Every organization, unpaginated.

        No pagination here on purpose: unlike users/incidents, the number
        of organizations on this platform is expected to be small (this
        is a platform-admin listing, not a per-tenant one) — adding
        cursor pagination for a handful of rows would be the "unnecessary
        abstraction" this project's ground rules ask to avoid.
        """
        stmt = select(Organization).order_by(Organization.name)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
