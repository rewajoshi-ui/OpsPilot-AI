# OpsPilot AI — Phase 4: LangGraph Checkpointing & Human-in-the-Loop Persistence

*Builds on Phases 0-3.*

## 1. Design

LangGraph's checkpointing is exactly the mechanism for this: every graph run is tied to a `thread_id` (we use the `incident.id`), and a **checkpointer** persists the graph's full state after every node. The graph is compiled with an `interrupt_after=["root_cause_agent"]` (or an explicit interrupt node), so execution genuinely pauses — not "returns and we simulate pausing" — after hypotheses are produced, and `graph.invoke(None, config={"configurable": {"thread_id": incident_id}})` resumes it later from exactly that point.

## 2. Phased Implementation (architecture stable, backend swappable)

| Phase | Checkpointer | When |
|---|---|---|
| Early development | `langgraph.checkpoint.memory.MemorySaver` | While iterating on agent logic — fast, no DB round-trips, but state is lost on process restart. Fine for dev loops, not for anything you'd demo as "production." |
| From Milestone onward (real implementation) | `langgraph.checkpoint.postgres.AsyncPostgresSaver` | Backed by our existing Postgres — checkpoints survive process restarts, which is the actual point of the feature. |

This is the same interface-swap pattern as `TelemetryBackend` (Phase 1) and `require_permission` (Phase 3): the **graph construction code never changes** — only which checkpointer instance is injected at startup, chosen by an environment variable (`CHECKPOINT_BACKEND=memory|postgres`). Recommend starting with `MemorySaver` while agent logic is unstable (Milestones covering agent implementation), switching to `AsyncPostgresSaver` no later than the milestone where the human-confirm/reject API endpoints are wired up — pausing/resuming is meaningless to test against a checkpointer that forgets state on restart.

## 3. State Schema Addition

```python
class InvestigationState(TypedDict):
    incident: IncidentContext
    plan: list[EvidenceRequest]
    evidence: dict[str, EvidenceBundle]
    hypotheses: list[RootCauseHypothesis]
    report_draft: str | None
    retries: dict[str, int]
    human_decision: Literal["pending", "confirmed", "rejected"] | None
    rejected_hypothesis_ids: list[str]   # accumulates across resumes, informs re-planning
```

## 4. Updated API Contract

`POST /incidents` still returns `202` with `investigation_run_id` — this **is** the `thread_id`. The graph runs until the interrupt, then stops; `incidents.status` moves to `awaiting_confirmation`.

```
POST /incidents/{id}/hypotheses/{hyp_id}/confirm
POST /incidents/{id}/hypotheses/{hyp_id}/reject
```
Both now map to: load the checkpoint by `thread_id=incident_id`, update `human_decision` (and `rejected_hypothesis_ids` on reject) via `graph.update_state(...)`, then call `graph.invoke(None, config=...)` to resume. Confirm proceeds to Report Generation; reject routes back to the Planner with the rejected hypothesis excluded from consideration, exactly the conditional edge sketched in Phase 1, Section 5.3 — the `HumanCheck` diamond in that diagram is now precisely this interrupt/resume point, not a metaphor.

## 5. Resume Sequence

```mermaid
sequenceDiagram
    participant Eng as Engineer (UI)
    participant API as Backend API
    participant CP as Postgres checkpointer
    participant Graph as LangGraph pipeline

    Graph->>CP: Persist state at interrupt (after root_cause_agent)
    API-->>Eng: status = awaiting_confirmation, hypotheses returned
    Eng->>API: POST .../reject
    API->>CP: Load checkpoint by thread_id
    API->>Graph: update_state(human_decision=rejected)
    API->>Graph: invoke(None) — resumes from checkpoint
    Graph->>Graph: Planner re-plans, excluding rejected hypothesis
    Graph->>CP: Persist new state at next interrupt
    API-->>Eng: new hypotheses
```

---

Design locked. Moving to implementation.
