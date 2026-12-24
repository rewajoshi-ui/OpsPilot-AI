"""The local lab uses the same investigation implementation as the backend."""

from backend.src.opspilot.agents.investigation import Evidence, Hypothesis, State, make_graph

__all__ = ["Evidence", "Hypothesis", "State", "make_graph"]
