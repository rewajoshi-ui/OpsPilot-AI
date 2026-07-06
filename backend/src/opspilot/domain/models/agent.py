"""AgentRun and AgentMemory (Phase 2, Section 2).

`AgentRun` is the AI-observability table (Phase 1, Section 5.4) — one row
per agent invocation. `AgentMemory` is distinct: cross-incident learned
associations for a future Reflection Agent, not a single incident's
record (Phase 2's "Key Design Decisions" explains the difference).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from opspilot.db.base import Base
from opspilot.domain.models.enums import AgentRunStatus
from opspilot.domain.models.mixins import UUIDPrimaryKeyMixin, pg_enum

if TYPE_CHECKING:
    from opspilot.domain.models.incident import Incident
    from opspilot.domain.models.organization import Organization

# Matches the embedding dimension used in embedding.py — both must agree
# with whatever embedding model is chosen in the agent-implementation
# milestone. 1536 is OpenAI's text-embedding-3-small dimension, used here
# as a reasonable, common default until that decision is made.
EMBEDDING_DIMENSIONS = 1536


class AgentRun(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "agent_runs"
    __table_args__ = (
        Index("ix_agent_runs_incident_id", "incident_id"),
        # GIN index so callers can filter/query into JSONB fields, e.g.
        # `output->>'confidence'` (Phase 2, "Indexing strategy").
        Index("ix_agent_runs_output_gin", "output", postgresql_using="gin"),
    )

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    input: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    output: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[AgentRunStatus] = mapped_column(
        pg_enum(AgentRunStatus, name="agent_run_status"), nullable=False
    )
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    incident: Mapped[Incident] = relationship(back_populates="agent_runs")

    def __repr__(self) -> str:
        return f"AgentRun(id={self.id!r}, agent_name={self.agent_name!r}, status={self.status!r})"


class AgentMemory(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "agent_memory"
    __table_args__ = (Index("ix_agent_memory_org_id", "org_id"),)

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(255), nullable=False)
    value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    # Nullable: not every learned-pattern row necessarily has an embedding
    # (some entries might be structured facts looked up by `key` alone).
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(EMBEDDING_DIMENSIONS), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    organization: Mapped[Organization] = relationship(back_populates="agent_memories")

    def __repr__(self) -> str:
        return f"AgentMemory(id={self.id!r}, key={self.key!r})"
