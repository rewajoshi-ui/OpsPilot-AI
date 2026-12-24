"""Authenticate active users and issue rotatable, revocable sessions."""

import hashlib
import hmac
import uuid
from datetime import UTC, datetime

from opspilot.core.config import Settings
from opspilot.core.exceptions import AuthenticationError, InvalidTokenError
from opspilot.core.jwt import TokenType, create_access_token, create_refresh_token, decode_token
from opspilot.core.security import hash_password, verify_password
from opspilot.domain.models.user import Session, User
from opspilot.repositories.organization import OrganizationRepository
from opspilot.repositories.session import SessionRepository
from opspilot.repositories.user import UserRepository

_DUMMY_HASH = hash_password("no-such-user-timing-safety-placeholder")


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthenticationService:
    def __init__(
        self,
        users: UserRepository,
        sessions: SessionRepository,
        organizations: OrganizationRepository,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._organizations = organizations

    async def authenticate(
        self, email: str, password: str, org_id: uuid.UUID | None = None
    ) -> User:
        user = (
            await self._users.get_by_email(org_id=org_id, email=email)
            if org_id
            else await self._users.get_by_email_any_org(email)
        )
        password_matches = verify_password(user.hashed_password if user else _DUMMY_HASH, password)
        if user is None or not password_matches:
            raise AuthenticationError("Invalid email or password.")
        if await self._organizations.get_by_id(user.org_id) is None:
            raise AuthenticationError("Invalid email or password.")
        return user

    def _tokens(self, user: User, sid: uuid.UUID, settings: Settings) -> tuple[str, str]:
        access = create_access_token(
            user_id=user.id,
            email=user.email,
            role=user.role.value,
            session_id=sid,
            settings=settings,
        )
        refresh = create_refresh_token(
            user_id=user.id,
            email=user.email,
            role=user.role.value,
            session_id=sid,
            settings=settings,
        )
        return access, refresh

    async def login(
        self, email: str, password: str, org_id: uuid.UUID | None, settings: Settings
    ) -> tuple[str, str, User]:
        user = await self.authenticate(email, password, org_id)
        sid = uuid.uuid4()
        access, refresh = self._tokens(user, sid, settings)
        self._sessions.add(
            Session(
                id=sid,
                user_id=user.id,
                refresh_token_hash=digest(refresh),
                expires_at=decode_token(refresh, settings=settings).exp,
            )
        )
        await self._sessions.commit()
        return access, refresh, user

    async def _validated(
        self, token: str, settings: Settings, token_type: TokenType, lock: bool = False
    ) -> tuple[User, Session]:
        payload = decode_token(token, settings=settings)
        if payload.type != token_type or payload.sid is None:
            raise InvalidTokenError("Invalid session token.")
        try:
            user_id = uuid.UUID(payload.sub)
        except ValueError as exc:
            raise InvalidTokenError("Invalid session token.") from exc
        session = (
            await self._sessions.lock(payload.sid)
            if lock
            else await self._sessions.get_by_id(payload.sid)
        )
        if (
            session is None
            or session.user_id != user_id
            or session.revoked_at is not None
            or session.expires_at <= datetime.now(UTC)
        ):
            raise InvalidTokenError("Invalid session token.")
        user = await self._users.get_by_id(user_id)
        if user is None or await self._organizations.get_by_id(user.org_id) is None:
            raise InvalidTokenError("Invalid session token.")
        if token_type == TokenType.REFRESH and not hmac.compare_digest(
            session.refresh_token_hash, digest(token)
        ):
            raise InvalidTokenError("Invalid session token.")
        return user, session

    async def current_user(self, token: str, settings: Settings) -> User:
        user, _ = await self._validated(token, settings, TokenType.ACCESS)
        return user

    async def refresh(self, token: str, settings: Settings) -> tuple[str, str]:
        user, session = await self._validated(token, settings, TokenType.REFRESH, lock=True)
        access, refresh = self._tokens(user, session.id, settings)
        session.refresh_token_hash = digest(refresh)
        # The original absolute session expiry remains enforced.
        await self._sessions.commit()
        return access, refresh

    async def logout(self, token: str, settings: Settings) -> None:
        _, session = await self._validated(token, settings, TokenType.ACCESS, lock=True)
        session.revoked_at = datetime.now(UTC)
        await self._sessions.commit()
