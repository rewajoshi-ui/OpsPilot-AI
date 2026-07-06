"""Embedding (Phase 2, Section 2) — backs the Historical Memory search.

One row per incident (coarse granularity, deliberately — see Phase 2's
"Key Design Decisions" for why per-incident, not per-log-line).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from opspilot.db.base import Base
from opspilot.domain.models.agent import EMBEDDING_DIMENSIONS
from opspilot.domain.models.mixins import UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from opspilot.domain.models.incident import Incident


class Embedding(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "embeddings"
    __table_args__ = (
        Index("ix_embeddings_incident_id", "incident_id"),
        # Approximate nearest-neighbor index for similarity search (Phase 2,
        # "Indexing strategy"). `lists=100` is a reasonable starting value
        # for a small corpus; pgvector's docs recommend roughly
        # sqrt(row_count) once there's real data to tune against.
        Index(
            "ix_embeddings_embedding_ivfflat",
            "embedding",
            postgresql_using="ivfflat",
            postgresql_with={"lists": 100},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS), nullable=False)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    incident: Mapped[Incident] = relationship(back_populates="embeddings")

    def __repr__(self) -> str:
        return f"Embedding(id={self.id!r}, incident_id={self.incident_id!r})"
