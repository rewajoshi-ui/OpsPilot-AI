"""Repository for User.

Note: `get_by_id` from `SoftDeleteRepositoryMixin` already excludes
soft-deleted users. `get_by_email` does the same, since "does this user
exist" should never say yes for a deleted account.
"""

import uuid
from datetime import datetime

from sqlalchemy import select

from opspilot.core.pagination import PaginationParams, RepositoryPage, decode_cursor, encode_cursor
from opspilot.domain.models.enums import UserRole
from opspilot.domain.models.user import User
from opspilot.repositories.base import BaseRepository, SoftDeleteRepositoryMixin


class UserRepository(SoftDeleteRepositoryMixin[User], BaseRepository[User]):
    model = User

    async def get_by_email(self, *, org_id: uuid.UUID, email: str) -> User | None:
        stmt = select(User).where(
            User.org_id == org_id,
            User.email == email,
            User.deleted_at.is_(None),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email_any_org(self, email: str) -> User | None:
        """Find a user by email without knowing their organization.

        Needed for login: `get_by_email` above requires an `org_id`
        because email uniqueness is enforced *per organization* (Phase 2),
        but a person logging in hasn't told us their org — only an email
        and a password. If the same email exists in more than one
        organization, this deterministically returns the oldest account;
        properly resolving "which org does this login belong to" when
        emails collide across tenants is a real limitation, left for a
        later Authentication milestone (e.g. an org-scoped login URL) —
        not something to solve here.
        """
        stmt = (
            select(User)
            .where(User.email == email, User.deleted_at.is_(None))
            .order_by(User.created_at)
            .limit(2)
        )
        result = await self._session.execute(stmt)
        matches = list(result.scalars().all())
        return matches[0] if len(matches) == 1 else None

    async def list_by_org_paginated(
        self,
        org_id: uuid.UUID,
        pagination: PaginationParams,
        *,
        role: UserRole | None = None,
    ) -> RepositoryPage[User]:
        """List users in an organization, most recently created first.

        Same keyset-pagination approach as
        `IncidentRepository.list_by_service_paginated` — see that method's
        docstring for why cursors carry (created_at, id) together.
        """
        stmt = select(User).where(User.org_id == org_id, User.deleted_at.is_(None))

        if role is not None:
            stmt = stmt.where(User.role == role)

        if pagination.cursor is not None:
            cursor = decode_cursor(pagination.cursor)
            cursor_created_at = datetime.fromisoformat(cursor.created_at)
            cursor_id = uuid.UUID(cursor.id)
            stmt = stmt.where(
                (User.created_at < cursor_created_at)
                | ((User.created_at == cursor_created_at) & (User.id < cursor_id))
            )

        stmt = stmt.order_by(User.created_at.desc(), User.id.desc()).limit(pagination.limit + 1)

        result = await self._session.execute(stmt)
        rows = list(result.scalars().all())

        has_more = len(rows) > pagination.limit
        items = rows[: pagination.limit]

        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(id_=str(last.id), created_at=last.created_at)

        return RepositoryPage[User](items=items, next_cursor=next_cursor, has_more=has_more)

