"""Repository for User.

Note: `get_by_id` from `SoftDeleteRepositoryMixin` already excludes
soft-deleted users. `get_by_email` does the same, since "does this user
exist" should never say yes for a deleted account.
"""

import uuid

from sqlalchemy import select

from opspilot.domain.models.user import User
from opspilot.repositories.base import BaseRepository, SoftDeleteRepositoryMixin


class UserRepository(BaseRepository[User], SoftDeleteRepositoryMixin[User]):
    model = User

    async def get_by_email(self, *, org_id: uuid.UUID, email: str) -> User | None:
        stmt = select(User).where(
            User.org_id == org_id,
            User.email == email,
            User.deleted_at.is_(None),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
