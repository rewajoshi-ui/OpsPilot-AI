"""User Management business logic.

Every method is scoped to an `org_id` — there is no "get any user by id
regardless of organization" here, deliberately: even before real
multi-tenant auth exists (Authentication phase), the service layer should
never make it easy to fetch a user across organization boundaries.
"""

import uuid

from opspilot.core.exceptions import ConflictError, NotFoundError
from opspilot.core.pagination import PaginationParams, RepositoryPage
from opspilot.core.security import hash_password
from opspilot.domain.models.enums import UserRole
from opspilot.domain.models.user import User
from opspilot.repositories.organization import OrganizationRepository
from opspilot.repositories.user import UserRepository
from opspilot.schemas.user import UserCreate, UserUpdate


class UserService:
    def __init__(self, users: UserRepository, organizations: OrganizationRepository) -> None:
        self._users = users
        self._organizations = organizations

    async def _get_organization_or_404(self, org_id: uuid.UUID) -> None:
        organization = await self._organizations.get_by_id(org_id)
        if organization is None:
            raise NotFoundError(f"Organization {org_id} not found.")

    async def create(self, org_id: uuid.UUID, data: UserCreate) -> User:
        await self._get_organization_or_404(org_id)

        existing = await self._users.get_by_email(org_id=org_id, email=data.email)
        if existing is not None:
            raise ConflictError(
                f"A user with email '{data.email}' already exists in this organization."
            )

        user = User(
            org_id=org_id,
            email=data.email,
            hashed_password=hash_password(data.password),
            role=data.role,
        )
        self._users.add(user)
        await self._users.commit()
        await self._users.refresh(user)
        return user

    async def get(self, org_id: uuid.UUID, user_id: uuid.UUID) -> User:
        user = await self._users.get_by_id(user_id)
        if user is None or user.org_id != org_id:
            raise NotFoundError(f"User {user_id} not found in organization {org_id}.")
        return user

    async def list_by_org(
        self, org_id: uuid.UUID, pagination: PaginationParams, *, role: UserRole | None = None
    ) -> RepositoryPage[User]:
        await self._get_organization_or_404(org_id)
        return await self._users.list_by_org_paginated(org_id, pagination, role=role)

    async def update(self, org_id: uuid.UUID, user_id: uuid.UUID, data: UserUpdate) -> User:
        user = await self.get(org_id, user_id)

        if data.email is not None and data.email != user.email:
            existing = await self._users.get_by_email(org_id=org_id, email=data.email)
            if existing is not None and existing.id != user_id:
                raise ConflictError(
                    f"A user with email '{data.email}' already exists in this organization."
                )
            user.email = data.email

        if data.role is not None:
            user.role = data.role

        await self._users.commit()
        await self._users.refresh(user)
        return user

    async def delete(self, org_id: uuid.UUID, user_id: uuid.UUID) -> None:
        user = await self.get(org_id, user_id)
        self._users.soft_delete(user)
        await self._users.commit()
