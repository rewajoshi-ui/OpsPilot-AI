"""Enums shared by ORM models.

Each is a `StrEnum` (not a plain `Enum`) so the value stored in the
database, the value serialized to JSON, and the value compared in Python
code are all the same string — no separate `.value` lookups needed
anywhere. Paired with `pg_enum()` in `mixins.py`, each becomes a native
Postgres enum type at the database level, not just a `VARCHAR` with
application-side validation.
"""

from enum import StrEnum


class UserRole(StrEnum):
    """Phase 2, Section 2 — kept as a plain two-value enum on purpose.

    See docs/architecture/Phase3-API-Contracts.md, Section 2 for how
    authorization is still designed to evolve into a real permissions
    model later without this enum needing to change.
    """

    ADMIN = "admin"
    ENGINEER = "engineer"


class IncidentStatus(StrEnum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    # Graph paused at the human-confirm interrupt (Phase 4).
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    RESOLVED = "resolved"
    CLOSED = "closed"


class IncidentSeverity(StrEnum):
    SEV1 = "sev1"
    SEV2 = "sev2"
    SEV3 = "sev3"
    SEV4 = "sev4"


class IncidentEventType(StrEnum):
    """What kind of thing happened, for one row in the incident timeline.

    JSONB `payload` on IncidentEvent carries the type-specific detail —
    this enum only says *what kind* of event it is, so the timeline can be
    rendered without needing to know every payload shape up front.
    """

    STATUS_CHANGE = "status_change"
    AGENT_STARTED = "agent_started"
    HYPOTHESIS_PROPOSED = "hypothesis_proposed"
    HYPOTHESIS_CONFIRMED = "hypothesis_confirmed"
    HYPOTHESIS_REJECTED = "hypothesis_rejected"
    COMMENT = "comment"
    DEPLOY_DETECTED = "deploy_detected"


class AgentRunStatus(StrEnum):
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"  # degraded output per an agent's retry policy — see Phase 1, Section 5.4


class ReportStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"


class NotificationChannel(StrEnum):
    SLACK = "slack"
    EMAIL = "email"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
