"""Redis client setup.

One client per process (connection-pooled internally by redis-py), handed
out via a FastAPI dependency the same way `get_db_session` hands out
database sessions. Used later for rate limiting (Phase 3, Section 7) and
as the Celery/worker broker (Phase 1, Section 8) — nothing depends on it
yet in this milestone.
"""

from collections.abc import AsyncGenerator

import redis.asyncio as redis

from opspilot.core.config import get_settings

_redis_client: redis.Redis | None = None


def get_redis_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(get_settings().redis_url, decode_responses=True)
    return _redis_client


async def get_redis() -> AsyncGenerator[redis.Redis]:
    """FastAPI dependency: `redis: Redis = Depends(get_redis)`."""
    yield get_redis_client()


async def close_redis() -> None:
    """Called once, at app shutdown (see main.py's lifespan)."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
