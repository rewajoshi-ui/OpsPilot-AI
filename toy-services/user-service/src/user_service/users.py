"""User Service business logic.

Fake data only: a small, fixed set of seeded users held in memory. This
is deliberately not backed by Postgres — the toy services exist to
generate realistic *traffic and failures* for the observability/agent
milestones to investigate (Phase 1, Section 2), not to be a second real
database layer. State resets on restart, which is fine for that purpose.
"""

from enum import StrEnum

from fastapi import APIRouter
from pydantic import BaseModel

from .errors import NotFoundError


class AccountStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING_VERIFICATION = "pending_verification"


class UserProfile(BaseModel):
    user_id: str
    name: str
    email: str
    status: AccountStatus


class UserPreferences(BaseModel):
    email_notifications: bool = True
    sms_notifications: bool = False
    theme: str = "light"
    language: str = "en"


class UpdatePreferencesRequest(BaseModel):
    email_notifications: bool | None = None
    sms_notifications: bool | None = None
    theme: str | None = None
    language: str | None = None


# Seed data — a handful of users covering each account status, so
# downstream services (order-service validating a user; a future chaos
# scenario) have something varied to interact with.
_USERS: dict[str, UserProfile] = {
    "u1": UserProfile(
        user_id="u1", name="Priya Sharma", email="priya@example.com", status=AccountStatus.ACTIVE
    ),
    "u2": UserProfile(
        user_id="u2", name="Arjun Mehta", email="arjun@example.com", status=AccountStatus.ACTIVE
    ),
    "u3": UserProfile(
        user_id="u3",
        name="Meera Nair",
        email="meera@example.com",
        status=AccountStatus.PENDING_VERIFICATION,
    ),
    "u4": UserProfile(
        user_id="u4",
        name="Rahul Verma",
        email="rahul@example.com",
        status=AccountStatus.SUSPENDED,
    ),
}

_PREFERENCES: dict[str, UserPreferences] = {user_id: UserPreferences() for user_id in _USERS}

router = APIRouter(prefix="/users", tags=["users"])


def _get_user_or_404(user_id: str) -> UserProfile:
    user = _USERS.get(user_id)
    if user is None:
        raise NotFoundError(f"User {user_id} not found.")
    return user


@router.get("/{user_id}", response_model=UserProfile)
async def get_user(user_id: str) -> UserProfile:
    return _get_user_or_404(user_id)


@router.get("/{user_id}/status", response_model=AccountStatus)
async def get_user_status(user_id: str) -> AccountStatus:
    return _get_user_or_404(user_id).status


@router.get("/{user_id}/preferences", response_model=UserPreferences)
async def get_user_preferences(user_id: str) -> UserPreferences:
    _get_user_or_404(user_id)
    return _PREFERENCES[user_id]


@router.patch("/{user_id}/preferences", response_model=UserPreferences)
async def update_user_preferences(user_id: str, data: UpdatePreferencesRequest) -> UserPreferences:
    _get_user_or_404(user_id)
    current = _PREFERENCES[user_id]
    updated = current.model_copy(update=data.model_dump(exclude_none=True))
    _PREFERENCES[user_id] = updated
    return updated
