"""Dependency injection for api/v1 routes.

Every route depends on a *service*, never a repository or a raw
`AsyncSession` — this file is the only place that constructs repositories
and wires them into services. Each `Depends(get_db_session)` resolves to
the same session within one request (FastAPI caches dependency results
per-request), so repositories sharing a request always share a
transaction.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot.db.session import get_db_session
from opspilot.repositories.organization import OrganizationRepository
from opspilot.repositories.project import ProjectRepository, ServiceRepository
from opspilot.repositories.user import UserRepository
from opspilot.repositories.session import SessionRepository
from opspilot.services.authentication_service import AuthenticationService
from opspilot.services.organization_service import OrganizationService
from opspilot.services.project_service import ProjectService
from opspilot.services.service_registry_service import ServiceRegistryService
from opspilot.services.user_service import UserService

DbSession = Annotated[AsyncSession, Depends(get_db_session)]


def get_organization_repository(session: DbSession) -> OrganizationRepository:
    return OrganizationRepository(session)


def get_user_repository(session: DbSession) -> UserRepository:
    return UserRepository(session)


def get_project_repository(session: DbSession) -> ProjectRepository:
    return ProjectRepository(session)


def get_service_repository(session: DbSession) -> ServiceRepository:
    return ServiceRepository(session)


def get_organization_service(
    organizations: Annotated[OrganizationRepository, Depends(get_organization_repository)],
) -> OrganizationService:
    return OrganizationService(organizations)


def get_user_service(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    organizations: Annotated[OrganizationRepository, Depends(get_organization_repository)],
) -> UserService:
    return UserService(users, organizations)


def get_project_service(
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    organizations: Annotated[OrganizationRepository, Depends(get_organization_repository)],
) -> ProjectService:
    return ProjectService(projects, organizations)


def get_service_registry_service(
    services: Annotated[ServiceRepository, Depends(get_service_repository)],
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> ServiceRegistryService:
    return ServiceRegistryService(services, projects)


def get_authentication_service(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    organizations: Annotated[OrganizationRepository, Depends(get_organization_repository)],
    session: DbSession,
) -> AuthenticationService:
    return AuthenticationService(users, SessionRepository(session), organizations)
