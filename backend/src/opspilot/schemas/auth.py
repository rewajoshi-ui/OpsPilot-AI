"""Authentication API schemas.

Deliberately just these two. No token/session schemas here — there's
nothing to issue yet (no JWT, no refresh token, no session record).
"""

from pydantic import BaseModel, EmailStr

from opspilot.schemas.user import UserRead


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    message: str
    user: UserRead
