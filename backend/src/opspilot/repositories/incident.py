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

from opspilot.core.pagination import PaginationParams, RepositoryPage, decode_cursor, encode_cursor
from opspilot.domain.models.embedding import Embedding
from opspilot.domain.models.incident import Incident, IncidentEvent
from opspilot.domain.models.project import Project, Service
from opspilot.domain.models.report import Report
from opspilot.repositories.base import BaseRepository, SoftDeleteRepositoryMixin


class IncidentRepository(SoftDeleteRepositoryMixin[Incident], BaseRepository[Incident]):
    model = Incident

    async def service_in_org(self, service_id: uuid.UUID, org_id: uuid.UUID) -> bool:
        stmt = (
            select(Service.id)
            .join(Project)
            .where(
                Service.id == service_id,
                Project.org_id == org_id,
                Service.deleted_at.is_(None),
                Project.deleted_at.is_(None),
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def scoped(
        self, incident_id: uuid.UUID, org_id: uuid.UUID, lock: bool = False
    ) -> Incident | None:
        stmt = (
            select(Incident)
            .join(Service)
            .join(Project)
            .where(
                Incident.id == incident_id,
                Project.org_id == org_id,
                Incident.deleted_at.is_(None),
                Service.deleted_at.is_(None),
                Project.deleted_at.is_(None),
            )
        )
        if lock:
            stmt = stmt.with_for_update(of=Incident).execution_options(populate_existing=True)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def events(self, incident_id: uuid.UUID) -> list[IncidentEvent]:
        stmt = (
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(IncidentEvent.created_at, IncidentEvent.id)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def report(self, incident_id: uuid.UUID) -> Report | None:
        stmt = select(Report).where(Report.incident_id == incident_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    def add_event(self, event: IncidentEvent) -> None:
        self._session.add(event)

    def add_report(self, report: Report) -> None:
        self._session.add(report)

    def add_embedding(self, embedding: Embedding) -> None:
        self._session.add(embedding)

    async def similar(
        self, org_id: uuid.UUID, vector: list[float], limit: int
    ) -> list[tuple[Incident, Embedding, float]]:
        distance = Embedding.embedding.cosine_distance(vector).label("distance")
        stmt = (
            select(Incident, Embedding, distance)
            .join(Embedding, Embedding.incident_id == Incident.id)
            .join(Service, Incident.service_id == Service.id)
            .join(Project, Service.project_id == Project.id)
            .where(
                Project.org_id == org_id,
                Incident.deleted_at.is_(None),
                Service.deleted_at.is_(None),
                Project.deleted_at.is_(None),
                distance < 0.95,
            )
            # Exact cosine search for the small demo; do not trust the untrained IVFFlat index.
            .order_by(distance + 0.0, Incident.id)
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).all()
        return [(incident, embedding, float(dist)) for incident, embedding, dist in rows]

    async def list_by_service_paginated(
        self, service_id: uuid.UUID, pagination: PaginationParams
    ) -> RepositoryPage[Incident]:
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

        return RepositoryPage[Incident](items=items, next_cursor=next_cursor, has_more=has_more)
