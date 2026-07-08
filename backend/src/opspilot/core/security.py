"""Password hashing and verification.

`hash_password` existed already (Platform Services, for account creation).
`verify_password` is the Authentication counterpart: checks a plaintext
password against a stored Argon2 hash. It deliberately does *not*
rehash-on-verify (a common Argon2 pattern when hashing parameters change)
— that's an Authentication-hardening concern for a later milestone, not
part of "can a user log in" at all.
"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(hashed_password: str, plain_password: str) -> bool:
    """True if `plain_password` matches the stored `hashed_password`.

    Any failure to verify — wrong password, or a malformed/foreign hash —
    returns `False` rather than raising. Callers (AuthenticationService)
    shouldn't need to know Argon2's specific exception types; "does this
    password match" is a yes/no question.
    """
    try:
        return _hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHash):
        return False
