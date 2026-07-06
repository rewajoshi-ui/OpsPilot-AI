"""AuditLog (Phase 2, Section 2).

Append-only: no `TimestampMixin` (no `updated_at`), no `SoftDeleteMixin`.
Nothing in the application layer should ever call UPDATE or DELETE
against this table — that property is what makes an audit log meaningful.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Index, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from opspilot.db.base import Base
from opspilot.domain.models.mixins import UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from opspilot.domain.models.organization import Organization


class AuditLog(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_org_id", "org_id"),
        # GIN index for filtering into the JSONB context, mirroring
        # AgentRun.output's index (Phase 2, "Indexing strategy"). Note:
        # references the *database* column name ("metadata"), not the
        # Python attribute name ("context") — see the mapped_column below.
        Index("ix_audit_logs_metadata_gin", "metadata", postgresql_using="gin"),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    # Named `context` in Python (mapped to the `metadata` column in the
    # database, per Phase 2's schema): `metadata` is a reserved attribute
    # name on every SQLAlchemy declarative model (`Base.metadata`), so the
    # Python-side attribute needs a different name than the column itself.
    context: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    organization: Mapped[Organization] = relationship(back_populates="audit_logs")

    def __repr__(self) -> str:
        return f"AuditLog(id={self.id!r}, action={self.action!r})"
