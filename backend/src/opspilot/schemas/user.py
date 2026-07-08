"""User API schemas.

`password` appears only in `UserCreate` — it's how the account is first
established, not an authentication flow. There is no password-change
field on `UserUpdate`; changing a password is Authentication phase's
responsibility, not Platform Services'.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from opspilot.domain.models.enums import UserRole


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=255)
    role: UserRole = UserRole.ENGINEER


class UserUpdate(BaseModel):
    email: EmailStr | None = None
    role: UserRole | None = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    role: UserRole
    created_at: datetime
    updated_at: datetime
