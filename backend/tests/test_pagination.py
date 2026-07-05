"""Unit tests for cursor pagination utilities."""

from datetime import UTC, datetime

import pytest

from opspilot.core.exceptions import ValidationAppError
from opspilot.core.pagination import decode_cursor, encode_cursor


def test_encode_then_decode_round_trips() -> None:
    created_at = datetime(2026, 7, 4, 14, 5, 0, tzinfo=UTC)

    cursor = encode_cursor(id_="inc_123", created_at=created_at)
    decoded = decode_cursor(cursor)

    assert decoded.id == "inc_123"
    assert decoded.created_at == created_at.isoformat()


def test_decode_rejects_malformed_cursor() -> None:
    with pytest.raises(ValidationAppError):
        decode_cursor("not-a-real-cursor")


def test_decode_rejects_valid_base64_but_invalid_json() -> None:
    import base64

    garbage = base64.urlsafe_b64encode(b"not json at all").decode("ascii")

    with pytest.raises(ValidationAppError):
        decode_cursor(garbage)
