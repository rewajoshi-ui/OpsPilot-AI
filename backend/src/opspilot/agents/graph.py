"""LangGraph investigation pipeline — placeholder.

The real graph (Planner -> Evidence -> Root Cause -> Report agents, the
InvestigationState schema, the human-confirm/reject interrupt) is built in
the agent-implementation milestone, per Phase 1 Section 5 and Phase 4.

This module exists now only so `main.py`'s startup sequence has a real
`get_checkpointer()` to call — reserving the slot — without the rest of
the app depending on agent internals that don't exist yet.
"""

from langgraph.checkpoint.memory import MemorySaver

from opspilot.core.config import CheckpointBackend, Settings


def get_checkpointer(settings: Settings) -> MemorySaver:
    """Return the configured LangGraph checkpointer.

    Always returns an in-memory checkpointer for now, regardless of
    `CHECKPOINT_BACKEND`. The Postgres-backed checkpointer (Phase 4) is
    wired in during the agent-implementation milestone, once there's an
    actual graph whose state needs to survive a process restart — adding
    it now would be persistence with nothing to persist.
    """
    if settings.checkpoint_backend == CheckpointBackend.POSTGRES:
        raise NotImplementedError(
            "Postgres-backed checkpointing lands with the agent-implementation "
            "milestone. Set CHECKPOINT_BACKEND=memory until then."
        )
    return MemorySaver()
