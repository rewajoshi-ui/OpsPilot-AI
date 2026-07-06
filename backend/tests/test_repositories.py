"""Repository integration tests.

Every test here uses the `db_session` fixture (see conftest.py) — a real
transactional Postgres session, rolled back after each test. These are
skipped automatically if no Postgres is reachable at `DATABASE_URL`; see
this phase's README notes for how to run them for real.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from opspilot.core.pagination import PaginationParams
from opspilot.domain.models.enums import IncidentSeverity, UserRole
from opspilot.domain.models.incident import Incident
from opspilot.domain.models.organization import Organization
from opspilot.domain.models.project import Project, Service
from opspilot.domain.models.user import User
from opspilot.repositories.incident import IncidentRepository
from opspilot.repositories.organization import OrganizationRepository
from opspilot.repositories.project import ProjectRepository, ServiceRepository
from opspilot.repositories.user import UserRepository


async def _make_org(session: AsyncSession, name: str = "Acme Corp") -> Organization:
    org = Organization(name=name)
    session.add(org)
    await session.flush()
    return org


async def _make_service(session: AsyncSession, org: Organization) -> Service:
    project = Project(org_id=org.id, name="Platform")
    session.add(project)
    await session.flush()

    service = Service(project_id=project.id, name="order-service")
    session.add(service)
    await session.flush()
    return service


class TestOrganizationRepository:
    async def test_create_and_get_by_id(self, db_session: AsyncSession) -> None:
        repo = OrganizationRepository(db_session)
        org = await _make_org(db_session, name="Initech")

        fetched = await repo.get_by_id(org.id)

        assert fetched is not None
        assert fetched.name == "Initech"

    async def test_get_by_name(self, db_session: AsyncSession) -> None:
        repo = OrganizationRepository(db_session)
        await _make_org(db_session, name="Hooli")

        fetched = await repo.get_by_name("Hooli")

        assert fetched is not None
        assert fetched.name == "Hooli"

    async def test_get_by_id_returns_none_for_unknown_id(
        self, db_session: AsyncSession
    ) -> None:
        repo = OrganizationRepository(db_session)

        assert await repo.get_by_id(uuid.uuid4()) is None


class TestUserRepository:
    async def test_get_by_email_is_scoped_to_organization(
        self, db_session: AsyncSession
    ) -> None:
        org_a = await _make_org(db_session, name="Org A")
        org_b = await _make_org(db_session, name="Org B")
        repo = UserRepository(db_session)

        user_a = User(
            org_id=org_a.id,
            email="priya@example.com",
            hashed_password="hashed",
            role=UserRole.ENGINEER,
        )
        db_session.add(user_a)
        await db_session.flush()

        # Same email, different org — must not be found when looking
        # under org_b, since email uniqueness is per-organization.
        found_in_a = await repo.get_by_email(org_id=org_a.id, email="priya@example.com")
        found_in_b = await repo.get_by_email(org_id=org_b.id, email="priya@example.com")

        assert found_in_a is not None
        assert found_in_b is None

    async def test_soft_deleted_user_is_excluded_from_get_by_id(
        self, db_session: AsyncSession
    ) -> None:
        org = await _make_org(db_session)
        repo = UserRepository(db_session)

        user = User(
            org_id=org.id, email="meera@example.com", hashed_password="hashed", role=UserRole.ADMIN
        )
        db_session.add(user)
        await db_session.flush()
        user_id = user.id

        repo.soft_delete(user)
        await db_session.flush()

        assert await repo.get_by_id(user_id) is None


class TestProjectAndServiceRepositories:
    async def test_list_by_org_excludes_other_orgs_projects(
        self, db_session: AsyncSession
    ) -> None:
        org_a = await _make_org(db_session, name="Org A")
        org_b = await _make_org(db_session, name="Org B")
        project_repo = ProjectRepository(db_session)

        db_session.add(Project(org_id=org_a.id, name="Platform"))
        db_session.add(Project(org_id=org_b.id, name="Growth"))
        await db_session.flush()

        org_a_projects = await project_repo.list_by_org(org_a.id)

        assert [p.name for p in org_a_projects] == ["Platform"]

    async def test_list_by_project_returns_services(self, db_session: AsyncSession) -> None:
        org = await _make_org(db_session)
        project = Project(org_id=org.id, name="Platform")
        db_session.add(project)
        await db_session.flush()

        service_repo = ServiceRepository(db_session)
        db_session.add(Service(project_id=project.id, name="order-service"))
        db_session.add(Service(project_id=project.id, name="user-service"))
        await db_session.flush()

        services = await service_repo.list_by_project(project.id)

        assert {s.name for s in services} == {"order-service", "user-service"}


class TestIncidentRepository:
    async def test_list_by_service_paginated_orders_most_recent_first(
        self, db_session: AsyncSession
    ) -> None:
        org = await _make_org(db_session)
        service = await _make_service(db_session, org)
        repo = IncidentRepository(db_session)

        base_time = datetime(2026, 7, 4, 12, 0, tzinfo=UTC)
        for i in range(3):
            db_session.add(
                Incident(
                    service_id=service.id,
                    title=f"Incident {i}",
                    severity=IncidentSeverity.SEV3,
                    opened_at=base_time.replace(hour=12 + i),
                )
            )
        await db_session.flush()

        page = await repo.list_by_service_paginated(
            service.id, PaginationParams(limit=25)
        )

        assert [i.title for i in page.items] == ["Incident 2", "Incident 1", "Incident 0"]
        assert page.has_more is False
        assert page.next_cursor is None

    async def test_list_by_service_paginated_respects_limit_and_cursor(
        self, db_session: AsyncSession
    ) -> None:
        org = await _make_org(db_session)
        service = await _make_service(db_session, org)
        repo = IncidentRepository(db_session)

        base_time = datetime(2026, 7, 4, 12, 0, tzinfo=UTC)
        for i in range(5):
            db_session.add(
                Incident(
                    service_id=service.id,
                    title=f"Incident {i}",
                    severity=IncidentSeverity.SEV3,
                    opened_at=base_time.replace(hour=12 + i),
                )
            )
        await db_session.flush()

        first_page = await repo.list_by_service_paginated(
            service.id, PaginationParams(limit=2)
        )
        assert [i.title for i in first_page.items] == ["Incident 4", "Incident 3"]
        assert first_page.has_more is True
        assert first_page.next_cursor is not None

        second_page = await repo.list_by_service_paginated(
            service.id, PaginationParams(limit=2, cursor=first_page.next_cursor)
        )
        assert [i.title for i in second_page.items] == ["Incident 2", "Incident 1"]
        assert second_page.has_more is True
