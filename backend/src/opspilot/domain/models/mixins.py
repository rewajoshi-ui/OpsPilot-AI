"""Reusable model mixins.

Every table in Phase 2's schema uses a UUID primary key and (almost every
table) `created_at`/`updated_at`. Rather than repeating those three
columns in every model, they're defined once here and mixed in — this is
the one piece of "abstraction" in the model layer, and it earns its place
because the alternative is copy-pasting the same three column
definitions into thirteen files and eventually letting them drift.

Not every table gets every mixin — see each model file's comments for
which mixins it uses and why (e.g. `IncidentEvent` and `AuditLog` are
deliberately append-only and skip `TimestampMixin`'s `updated_at`).
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func


class UUIDPrimaryKeyMixin:
    """A UUID primary key, generated in Python (`uuid.uuid4`) at insert time.

    `Uuid(as_uuid=True)` is SQLAlchemy 2.0's dialect-aware UUID type — it
    renders as Postgres's native `UUID` column (what Phase 2 specifies)
    without a Postgres-specific import, and every foreign key elsewhere
    that points at one of these primary keys (`Mapped[uuid.UUID]`, no
    explicit type) resolves to this same underlying type automatically.

    Generated client-side rather than via a Postgres server default
    (`gen_random_uuid()`) so a newly-constructed object already has its
    id available before the INSERT — useful for building related rows in
    the same transaction without a round-trip.
    """

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    """`created_at` / `updated_at`, both server-side timestamps.

    Using `server_default=func.now()` (not a Python-side default) means
    the timestamp is assigned by Postgres at insert time — correct even if
    multiple app instances have slightly different clocks.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class SoftDeleteMixin:
    """`deleted_at`, nullable. NULL means "not deleted."

    Per Phase 2, Section 3: product entities (incidents, services,
    projects, users) are soft-deleted so the API can never accidentally
    make a row disappear irrecoverably. Repositories are responsible for
    filtering `deleted_at IS NULL` on normal reads — see
    `repositories/base.py`.
    """

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


def pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    """Build a native Postgres enum column type from a StrEnum.

    `values_callable` is required — without it, SQLAlchemy stores the
    Python *member name* (e.g. "ADMIN") instead of the string *value*
    (e.g. "admin"), which would silently mismatch every enum value in
    Phase 2's schema and in the API contracts (Phase 3).
    """
    return Enum(
        enum_cls,
        name=name,
        native_enum=True,
        values_callable=lambda obj: [member.value for member in _members(obj)],
    )


def _members(enum_cls: type[StrEnum]) -> Sequence[StrEnum]:
    return list(enum_cls)
