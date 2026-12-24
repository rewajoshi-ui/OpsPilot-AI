"""Persist only token digests; lock sessions during rotation."""

import uuid

from sqlalchemy import select

from opspilot.domain.models.user import Session
from opspilot.repositories.base import BaseRepository


class SessionRepository(BaseRepository[Session]):
    model = Session

    async def lock(self, session_id: uuid.UUID) -> Session | None:
        result = await self._session.execute(
            select(Session)
            .where(Session.id == session_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()
