"""Repository for Incident.

`list_by_service_paginated` is the one repository method in this phase
that does more than basic CRUD — it exists to prove out the cursor
pagination utilities from the backend-foundation phase (`core/pagination`)
against a real table, ahead of the incidents API that will use the same
pattern later (Phase 3, Section 5).
"""

import uuid
from datetime import datetime

from sqlalchemy import select

from opspilot.core.pagination import PaginationParams, decode_cursor, encode_cursor
from opspilot.domain.models.incident import Incident
from opspilot.repositories.base import BaseRepository, SoftDeleteRepositoryMixin
from opspilot.schemas.pagination import CursorPage


class IncidentRepository(BaseRepository[Incident], SoftDeleteRepositoryMixin[Incident]):
    model = Incident

    async def list_by_service_paginated(
        self, service_id: uuid.UUID, pagination: PaginationParams
    ) -> CursorPage[Incident]:
        """List incidents for a service, most recently opened first.

        Cursor semantics: `CursorData.created_at` here holds the cited
        incident's `opened_at` value, not literally its `created_at`
        column — the pagination schema's field name is generic on
        purpose (see schemas/pagination.py) and is reused for whichever
        timestamp a given list endpoint sorts by.
        """
        stmt = select(Incident).where(
            Incident.service_id == service_id, Incident.deleted_at.is_(None)
        )

        if pagination.cursor is not None:
            cursor = decode_cursor(pagination.cursor)
            cursor_opened_at = datetime.fromisoformat(cursor.created_at)
            cursor_id = uuid.UUID(cursor.id)
            # Keyset pagination: strictly "before" the cursor row, using
            # (opened_at, id) together so rows with an identical timestamp
            # don't get skipped or repeated across pages.
            stmt = stmt.where(
                (Incident.opened_at < cursor_opened_at)
                | ((Incident.opened_at == cursor_opened_at) & (Incident.id < cursor_id))
            )

        stmt = stmt.order_by(Incident.opened_at.desc(), Incident.id.desc()).limit(
            pagination.limit + 1
        )

        result = await self._session.execute(stmt)
        rows = list(result.scalars().all())

        has_more = len(rows) > pagination.limit
        items = rows[: pagination.limit]

        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(id_=str(last.id), created_at=last.opened_at)

        return CursorPage[Incident](items=items, next_cursor=next_cursor, has_more=has_more)
