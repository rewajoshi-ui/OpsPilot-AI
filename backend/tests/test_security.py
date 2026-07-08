"""Unit tests for core/security.py. No database needed."""

from opspilot.core.security import hash_password, verify_password


def test_verify_password_accepts_correct_password() -> None:
    hashed = hash_password("correct-horse-battery-staple")

    assert verify_password(hashed, "correct-horse-battery-staple") is True


def test_verify_password_rejects_incorrect_password() -> None:
    hashed = hash_password("correct-horse-battery-staple")

    assert verify_password(hashed, "wrong-password") is False


def test_verify_password_rejects_malformed_hash() -> None:
    """A non-Argon2 string should fail verification, not raise."""
    assert verify_password("not-a-real-hash", "anything") is False


def test_hash_password_produces_different_hashes_for_same_password() -> None:
    """Argon2 salts each hash — two hashes of the same password must
    differ, even though both verify correctly.
    """
    first = hash_password("same-password")
    second = hash_password("same-password")

    assert first != second
    assert verify_password(first, "same-password") is True
    assert verify_password(second, "same-password") is True
