"""LogEntry and MetricPoint (Phase 2, Section 2).

These are evidence-citation tables, not the telemetry firehose — they
store only the specific log lines / metric points an agent cited as
evidence for a hypothesis. The actual raw telemetry lives in Loki/
Prometheus (Phase 1, Section 3) and is queried live through the
`TelemetryBackend` interface. See Phase 2's callout on this exact point.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from opspilot.db.base import Base
from opspilot.domain.models.mixins import UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from opspilot.domain.models.incident import Incident
    from opspilot.domain.models.project import Service


class LogEntry(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "logs"
    __table_args__ = (
        Index("ix_logs_incident_id", "incident_id"),
        Index("ix_logs_service_id", "service_id"),
    )

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    incident: Mapped[Incident] = relationship(back_populates="logs")
    service: Mapped[Service] = relationship()

    def __repr__(self) -> str:
        return f"LogEntry(id={self.id!r}, level={self.level!r})"


class MetricPoint(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "metrics"
    __table_args__ = (
        Index("ix_metrics_incident_id", "incident_id"),
        Index("ix_metrics_service_id", "service_id"),
    )

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    metric_name: Mapped[str] = mapped_column(String(100), nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)

    incident: Mapped[Incident] = relationship(back_populates="metrics")
    service: Mapped[Service] = relationship()

    def __repr__(self) -> str:
        return f"MetricPoint(id={self.id!r}, metric_name={self.metric_name!r})"
