"""Incident and IncidentEvent (Phase 2, Section 2).

`IncidentEvent` is deliberately event-sourced (append-only) rather than
overwriting fields on `Incident` directly — it has no `updated_at` and no
`SoftDeleteMixin` on purpose: the whole point of a timeline is that
nothing in it is ever edited or removed. See Phase 2's "Key Design
Decisions" section for the full reasoning.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from opspilot.db.base import Base
from opspilot.domain.models.enums import IncidentEventType, IncidentSeverity, IncidentStatus
from opspilot.domain.models.mixins import (
    SoftDeleteMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    pg_enum,
)

if TYPE_CHECKING:
    from opspilot.domain.models.agent import AgentRun
    from opspilot.domain.models.embedding import Embedding
    from opspilot.domain.models.project import Service
    from opspilot.domain.models.report import Report
    from opspilot.domain.models.telemetry import LogEntry, MetricPoint
    from opspilot.domain.models.user import User


class Incident(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_service_id", "service_id"),
        # Backs the dashboard's primary query: "open incidents for this
        # service, most recent first" (Phase 2, "Indexing strategy").
        Index("ix_incidents_service_status_opened", "service_id", "status", "opened_at"),
    )

    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    # Nullable: an incident can be system-triggered (a monitoring rule
    # firing) with no human reporter, per Phase 2, Section 2.
    reported_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[IncidentStatus] = mapped_column(
        pg_enum(IncidentStatus, name="incident_status"),
        nullable=False,
        default=IncidentStatus.OPEN,
    )
    severity: Mapped[IncidentSeverity] = mapped_column(
        pg_enum(IncidentSeverity, name="incident_severity"), nullable=False
    )
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    service: Mapped[Service] = relationship(back_populates="incidents")
    reported_by_user: Mapped[User | None] = relationship(
        back_populates="reported_incidents", foreign_keys=[reported_by]
    )
    events: Mapped[list[IncidentEvent]] = relationship(
        back_populates="incident",
        cascade="all, delete-orphan",
        order_by="IncidentEvent.created_at",
    )
    agent_runs: Mapped[list[AgentRun]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )
    embeddings: Mapped[list[Embedding]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )
    report: Mapped[Report | None] = relationship(
        back_populates="incident", cascade="all, delete-orphan", uselist=False
    )
    logs: Mapped[list[LogEntry]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )
    metrics: Mapped[list[MetricPoint]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"Incident(id={self.id!r}, title={self.title!r}, status={self.status!r})"


class IncidentEvent(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "incident_events"
    __table_args__ = (Index("ix_incident_events_incident_id", "incident_id"),)

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[IncidentEventType] = mapped_column(
        pg_enum(IncidentEventType, name="incident_event_type"), nullable=False
    )
    # JSONB, not a fixed set of columns: new event types can carry
    # whatever shape of detail they need without a schema migration —
    # the same "flexible container" pattern as the LangGraph evidence bag
    # (Phase 1, Section 5.2).
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    incident: Mapped[Incident] = relationship(back_populates="events")

    def __repr__(self) -> str:
        return f"IncidentEvent(id={self.id!r}, event_type={self.event_type!r})"
