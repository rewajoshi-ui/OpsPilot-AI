"""Recommendation Service business logic.

Deterministic only, as scoped — no ML, no LLM. Recommendations are
computed from a fixed product catalog plus a simple, reproducible rule:
hash the user_id to pick a stable starting point in the catalog, then
boost categories the user has actually interacted with (recorded via
`POST .../history`). Same user_id + same history always produces the
same recommendations — a property worth keeping, since a nondeterministic
recommendation service would make future investigation scenarios
("why did the recommendations look wrong") impossible to reproduce.
"""

import hashlib
from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel

from .logging_config import get_logger

log = get_logger(__name__)


class Product(BaseModel):
    product_id: str
    name: str
    category: str


class RecommendationHistoryEntry(BaseModel):
    product_id: str
    viewed_at: datetime


class RecordHistoryRequest(BaseModel):
    product_id: str


# A small, fixed catalog — deliberately not backed by a database (same
# reasoning as user-service's seed data: this exists to be realistic
# traffic to observe, not a second product database).
_CATALOG: list[Product] = [
    Product(product_id="p1", name="Wireless Mouse", category="electronics"),
    Product(product_id="p2", name="Mechanical Keyboard", category="electronics"),
    Product(product_id="p3", name="Standing Desk", category="furniture"),
    Product(product_id="p4", name="Office Chair", category="furniture"),
    Product(product_id="p5", name="Notebook Set", category="stationery"),
    Product(product_id="p6", name="Fountain Pen", category="stationery"),
    Product(product_id="p7", name="Desk Lamp", category="furniture"),
    Product(product_id="p8", name="USB-C Hub", category="electronics"),
]

_HISTORY: dict[str, list[RecommendationHistoryEntry]] = {}

router = APIRouter(prefix="/users/{user_id}/recommendations", tags=["recommendations"])


def _stable_offset(user_id: str, modulus: int) -> int:
    """A deterministic, evenly-distributed index derived from user_id.

    Uses a hash rather than Python's built-in `hash()`, which is
    salted per-process (`PYTHONHASHSEED`) and would make "same input,
    same output" false across restarts — the opposite of what this
    service is supposed to guarantee.
    """
    digest = hashlib.sha256(user_id.encode()).hexdigest()
    return int(digest, 16) % modulus


def _preferred_categories(user_id: str) -> set[str]:
    viewed_product_ids = {entry.product_id for entry in _HISTORY.get(user_id, [])}
    return {product.category for product in _CATALOG if product.product_id in viewed_product_ids}


def _recommend(user_id: str, *, limit: int = 4) -> list[Product]:
    preferred = _preferred_categories(user_id)
    offset = _stable_offset(user_id, len(_CATALOG))

    # Deterministically rotate the catalog starting at the user's offset,
    # then stable-sort so preferred-category items float to the front —
    # `sorted` with a boolean key is stable, so ties keep the rotation order.
    rotated = _CATALOG[offset:] + _CATALOG[:offset]
    ranked = sorted(rotated, key=lambda product: product.category not in preferred)
    return ranked[:limit]


@router.get("", response_model=list[Product])
async def get_recommendations(user_id: str) -> list[Product]:
    return _recommend(user_id)


@router.post("/history", response_model=RecommendationHistoryEntry, status_code=201)
async def record_history(user_id: str, data: RecordHistoryRequest) -> RecommendationHistoryEntry:
    entry = RecommendationHistoryEntry(product_id=data.product_id, viewed_at=datetime.now(UTC))
    _HISTORY.setdefault(user_id, []).append(entry)
    log.info("recommendation_history_recorded", user_id=user_id, product_id=data.product_id)
    return entry


@router.get("/history", response_model=list[RecommendationHistoryEntry])
async def get_history(user_id: str) -> list[RecommendationHistoryEntry]:
    return _HISTORY.get(user_id, [])
