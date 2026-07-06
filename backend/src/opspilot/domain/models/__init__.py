"""Imports every ORM model so `Base.metadata` is fully populated.

Alembic's `env.py` imports this package (not individual model modules)
specifically so autogenerate and `create_all`-style schema creation see
every table. Adding a new model file: write it, add one import line here.
"""

from opspilot.domain.models.agent import AgentMemory, AgentRun
from opspilot.domain.models.audit import AuditLog
from opspilot.domain.models.embedding import Embedding
from opspilot.domain.models.incident import Incident, IncidentEvent
from opspilot.domain.models.notification import Notification
from opspilot.domain.models.organization import Organization
from opspilot.domain.models.project import Project, Service
from opspilot.domain.models.report import Report
from opspilot.domain.models.telemetry import LogEntry, MetricPoint
from opspilot.domain.models.user import APIKey, Session, User

__all__ = [
    "APIKey",
    "AgentMemory",
    "AgentRun",
    "AuditLog",
    "Embedding",
    "Incident",
    "IncidentEvent",
    "LogEntry",
    "MetricPoint",
    "Notification",
    "Organization",
    "Project",
    "Report",
    "Service",
    "Session",
    "User",
]
