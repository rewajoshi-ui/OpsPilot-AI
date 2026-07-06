"""Report (Phase 2, Section 2) — the postmortem draft, one per incident."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from opspilot.db.base import Base
from opspilot.domain.models.enums import ReportStatus
from opspilot.domain.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, pg_enum

if TYPE_CHECKING:
    from opspilot.domain.models.incident import Incident


class Report(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "reports"
    __table_args__ = (
        # Enforces "one report per incident" (Phase 2, Section 2) at the
        # database level, not just in application code.
        UniqueConstraint("incident_id", name="uq_reports_incident_id"),
    )

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[ReportStatus] = mapped_column(
        pg_enum(ReportStatus, name="report_status"), nullable=False, default=ReportStatus.DRAFT
    )

    incident: Mapped[Incident] = relationship(back_populates="report")

    def __repr__(self) -> str:
        return f"Report(id={self.id!r}, incident_id={self.incident_id!r}, status={self.status!r})"
