"""Authentication API schemas.

`LoginResponse` now carries the issued JWTs alongside the user. There are
no separate token/session schemas beyond what's here — no session record
exists yet (that's a later Authentication milestone).
"""

import uuid

from pydantic import BaseModel, EmailStr

from opspilot.schemas.user import UserRead


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    org_id: uuid.UUID | None = None


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserRead


class RefreshRequest(BaseModel):
    refresh_token: str


class RefreshResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

