"""Shared pagination response models.

`CursorPage` is generic so every list endpoint returns the same envelope
shape (Phase 3 API Contracts, Section 5) regardless of what it's a list
of — incidents today, agent runs or audit logs later.
"""

from pydantic import BaseModel


class CursorData(BaseModel):
    """The decoded contents of an opaque pagination cursor.

    `created_at` is included alongside `id` so ordering stays stable even
    when two rows share the same timestamp — sorting by (created_at, id)
    together is what makes the cursor unambiguous.
    """

    id: str
    created_at: str


class CursorPage[T](BaseModel):
    items: list[T]
    next_cursor: str | None
    has_more: bool
