"""Password hashing.

Deliberately minimal: `hash_password` only. There is no `verify_password`,
no token issuance, no login endpoint here — those belong to the
Authentication phase. This exists now purely because User Management
needs to turn a plaintext password into something storable in
`users.hashed_password` (Phase 2) at creation time.
"""

from argon2 import PasswordHasher

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)
