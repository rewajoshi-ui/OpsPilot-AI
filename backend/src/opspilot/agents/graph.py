"""Build the actual incident graph with memory or durable PostgreSQL checkpoints."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from opspilot.agents.investigation import make_graph
from opspilot.core.config import CheckpointBackend, Settings


@asynccontextmanager
async def graph_session(settings: Settings, *, setup: bool = False) -> AsyncIterator[Any]:
    if settings.checkpoint_backend == CheckpointBackend.MEMORY:
        yield make_graph()
        return
    # SQLAlchemy uses asyncpg, whereas LangGraph's saver uses psycopg.
    dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
        if setup:
            await saver.setup()
        yield make_graph(saver)
