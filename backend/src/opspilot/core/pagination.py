"""Cursor pagination utilities.

Why cursor-based, not offset (`?page=2`): offset pagination re-counts and
re-skips rows on every request, which gets slower as a table grows and
gives inconsistent results when rows are inserted between page requests
(exactly what happens to a fast-moving table like incident_events). A
cursor — "give me rows after this specific row" — avoids both problems
and is the standard choice for this kind of data (Phase 3, Section 1).

The cursor itself is just base64-encoded JSON. It's not encrypted or
signed — it's not a secret, it's a resumption token. Callers should treat
it as opaque and never construct one by hand.
"""

import base64
from datetime import datetime

from fastapi import Query
from pydantic import BaseModel, ValidationError

from opspilot.core.exceptions import ValidationAppError
from opspilot.schemas.pagination import CursorData

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


def encode_cursor(*, id_: str, created_at: datetime) -> str:
    """Build an opaque cursor pointing at a specific row."""
    data = CursorData(id=id_, created_at=created_at.isoformat())
    payload = data.model_dump_json().encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii")


def decode_cursor(cursor: str) -> CursorData:
    """Decode a cursor produced by `encode_cursor`.

    Raises ValidationAppError (not a raw exception) on anything malformed —
    a tampered or stale cursor is a client input error, not a server error.
    """
    try:
        payload = base64.urlsafe_b64decode(cursor.encode("ascii"))
        return CursorData.model_validate_json(payload)
    except (ValueError, ValidationError) as exc:
        raise ValidationAppError("Invalid pagination cursor.") from exc


class PaginationParams(BaseModel):
    cursor: str | None = None
    limit: int = DEFAULT_PAGE_SIZE


def pagination_params(
    cursor: str | None = Query(
        default=None, description="Opaque cursor from a previous page's next_cursor"
    ),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
) -> PaginationParams:
    """FastAPI dependency: `Depends(pagination_params)` on any list endpoint."""
    return PaginationParams(cursor=cursor, limit=limit)
