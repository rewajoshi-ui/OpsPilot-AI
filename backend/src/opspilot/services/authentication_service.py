"""Authentication business logic.

Scope, deliberately: verify an email/password pair and return the
matching User, or raise. No JWTs, no sessions, no refresh tokens — those
are later Authentication milestones. This is just "can this person prove
they are this user."
"""

from opspilot.core.exceptions import AuthenticationError
from opspilot.core.security import hash_password, verify_password
from opspilot.domain.models.user import User
from opspilot.repositories.user import UserRepository

# A precomputed Argon2 hash of an unguessable, unused password. Verified
# against whenever no user is found, so an unknown-email request does the
# same Argon2 work as a known-email/wrong-password request — without
# this, "no such user" would return measurably faster than "wrong
# password" and an attacker could use that timing gap to enumerate
# registered emails.
_DUMMY_HASH = hash_password("no-such-user-timing-safety-placeholder")


class AuthenticationService:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def authenticate(self, email: str, password: str) -> User:
        """Return the User matching `email`/`password`, or raise.

        Raises the same `AuthenticationError` whether the email doesn't
        exist or the password is wrong — see that exception's docstring
        for why — and always performs a real Argon2 verify (against
        `_DUMMY_HASH` when no user was found) so the two cases take the
        same amount of time.
        """
        user = await self._users.get_by_email_any_org(email)
        hashed_password = user.hashed_password if user is not None else _DUMMY_HASH
        password_matches = verify_password(hashed_password, password)

        if user is None or not password_matches:
            raise AuthenticationError("Invalid email or password.")

        return user
