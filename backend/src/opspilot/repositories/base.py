"""Generic base repository.

Every entity-specific repository (OrganizationRepository, UserRepository,
...) inherits from this and only adds the queries specific to that
entity. This is the *only* layer that imports SQLAlchemy's session API
directly — services depend on repositories, never on `AsyncSession`.

`ModelT` is bound to `Base` so `self.model` is always a real ORM class,
which is what lets `get_by_id` and `add` be written once here instead of
once per entity.
"""

import datetime as dt
import uuid
from typing import Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, id_: uuid.UUID) -> ModelT | None:
        """Fetch by primary key, or None if it doesn't exist.

        Deliberately does not filter on `deleted_at` — subclasses for
        soft-deletable models override this (see `SoftDeleteRepositoryMixin`
        below) so "not soft-deleted" is opt-in per entity, matching which
        models actually have a `deleted_at` column.
        """
        return await self._session.get(self.model, id_)

    def add(self, entity: ModelT) -> ModelT:
        """Stage a new entity for insertion.

        Does not commit — committing is the caller's responsibility (a
        service coordinating a use case, or a test's fixture), so multiple
        repository calls can participate in one transaction.
        """
        self._session.add(entity)
        return entity

    async def delete(self, entity: ModelT) -> None:
        """Hard-delete. Only appropriate for tables with no SoftDeleteMixin
        (e.g. Session, AuditLog's append-only cousins) — soft-deletable
        entities should be soft-deleted by the service layer instead of
        calling this.
        """
        await self._session.delete(entity)

    async def commit(self) -> None:
        """Finalize the current transaction.

        Called by the service layer, once, after all the repository calls
        for a use case have been made — a service coordinating multiple
        writes (e.g. "create a user, then record an audit event") commits
        once at the end, not after each individual call. Keeping this on
        the repository (rather than having services import `AsyncSession`
        directly) means services never touch SQLAlchemy at all.
        """
        await self._session.commit()

    async def refresh(self, entity: ModelT) -> None:
        """Reload server-generated values (e.g. `created_at`) after a commit."""
        await self._session.refresh(entity)


class SoftDeleteRepositoryMixin(Generic[ModelT]):
    """Mixed into repositories for models that have `deleted_at`.

    Overrides `get_by_id` to exclude soft-deleted rows by default, and
    adds `soft_delete` as the normal way to remove one of these entities.
    A repository for a soft-deletable model should inherit from both
    `BaseRepository[Model]` and this mixin.
    """

    model: type[ModelT]
    _session: AsyncSession

    async def get_by_id(self, id_: uuid.UUID) -> ModelT | None:
        stmt = select(self.model).where(
            self.model.id == id_,  # type: ignore[attr-defined]
            self.model.deleted_at.is_(None),  # type: ignore[attr-defined]
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    def soft_delete(self, entity: ModelT) -> None:
        entity.deleted_at = dt.datetime.now(dt.UTC)  # type: ignore[attr-defined]
