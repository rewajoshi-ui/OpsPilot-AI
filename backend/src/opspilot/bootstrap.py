"""Provision one tenant and initial admin directly in the configured local DB."""

import argparse
import asyncio
from getpass import getpass

# Populate SQLAlchemy relationships.
import opspilot.domain.models  # noqa: F401
from opspilot.core.config import Environment, get_settings
from opspilot.core.security import hash_password
from opspilot.db.session import get_engine, get_session_factory
from opspilot.domain.models.enums import UserRole
from opspilot.domain.models.organization import Organization
from opspilot.domain.models.project import Project, Service
from opspilot.domain.models.user import User
from opspilot.repositories.organization import OrganizationRepository
from opspilot.schemas.organization import OrganizationCreate
from opspilot.schemas.user import UserCreate


async def create(org_name: str, email: str, password: str, demo: bool = False) -> None:
    if get_settings().environment != Environment.LOCAL:
        raise SystemExit("Bootstrap is restricted to local development.")
    org_data = OrganizationCreate(name=org_name)
    user_data = UserCreate(email=email, password=password, role=UserRole.ADMIN)
    async with get_session_factory()() as session:
        repo = OrganizationRepository(session)
        if await repo.get_by_name(org_data.name):
            raise SystemExit("Organization name already exists; no data changed.")
        org = Organization(name=org_data.name)
        session.add(org)
        await session.flush()
        session.add(
            User(
                org_id=org.id,
                email=user_data.email,
                role=UserRole.ADMIN,
                hashed_password=hash_password(user_data.password),
            )
        )
        if demo:
            project = Project(org_id=org.id, name="Toy Commerce")
            session.add(project)
            await session.flush()
            session.add_all(
                [
                    Service(project_id=project.id, name=name)
                    for name in (
                        "order-service",
                        "user-service",
                        "notification-service",
                    )
                ]
            )
        await session.commit()
        print(f"Created local organization {org.id} with admin {user_data.email}.")
    await get_engine().dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument(
        "--demo", action="store_true", help="Create a fictional project and service registry."
    )
    args = parser.parse_args()
    password = getpass("New local admin password (8+ characters): ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords differ; no data changed.")
    asyncio.run(create(args.org, args.email, password, args.demo))


if __name__ == "__main__":
    main()
