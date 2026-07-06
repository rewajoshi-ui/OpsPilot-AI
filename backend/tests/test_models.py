"""Unit tests for ORM model definitions.

These don't touch a database at all — they test the Python-level shape
of the models: enum values, the `pg_enum` helper, and `__repr__` output.
Anything that needs an actual INSERT/SELECT belongs in
test_repositories.py instead.
"""

import uuid

from opspilot.domain.models.enums import IncidentSeverity, IncidentStatus, UserRole
from opspilot.domain.models.mixins import pg_enum
from opspilot.domain.models.organization import Organization


def test_user_role_values_are_lowercase_strings() -> None:
    assert UserRole.ADMIN == "admin"
    assert UserRole.ENGINEER == "engineer"


def test_pg_enum_uses_string_values_not_member_names() -> None:
    """Regression test for the exact bug `pg_enum`'s `values_callable`
    exists to prevent: without it, SQLAlchemy would store "OPEN" instead
    of "open" and silently break every string comparison against the
    Phase 3 API contracts.
    """
    enum_type = pg_enum(IncidentStatus, name="incident_status")

    assert enum_type.enums == [status.value for status in IncidentStatus]
    assert "open" in enum_type.enums
    assert "OPEN" not in enum_type.enums


def test_incident_severity_has_four_levels() -> None:
    assert {s.value for s in IncidentSeverity} == {"sev1", "sev2", "sev3", "sev4"}


def test_organization_repr_includes_id_and_name() -> None:
    org = Organization(id=uuid.uuid4(), name="Acme Corp")

    assert "Acme Corp" in repr(org)
    assert str(org.id) in repr(org)
