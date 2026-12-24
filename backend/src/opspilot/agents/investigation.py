"""Explainable incident workflow, with actual LangGraph stages and review pause.

No LLM calls, credentials, or remote telemetry. Rule scores are not probabilities.
"""

from __future__ import annotations

import os
from typing import Any, TypedDict

# This lab uses only local synthetic data; do not emit traces to hosted services.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt


class Evidence(TypedDict):
    id: str
    service: str
    method: str
    path: str
    status: int | None
    latency_ms: float
    request_id: str
    error_code: str
    source: str


class Hypothesis(TypedDict):
    id: str
    title: str
    score: int
    explanation: str
    evidence_ids: list[str]
    next_step: str


class State(TypedDict, total=False):
    scenario: str
    source: str
    observations: list[Evidence]
    plan: list[str]
    evidence: list[Evidence]
    hypotheses: list[Hypothesis]
    review: dict[str, str]
    report: dict[str, Any]


def planner(state: State) -> State:
    return {
        "plan": [
            "Inspect the user lookup, checkout, and notification probes.",
            "Compare business endpoint failures with the checkout dependency outcome.",
            "Rank supported hypotheses, then request human review; no remediation is automatic.",
        ]
    }


def collect(state: State) -> State:
    # The upstream adapter has already captured or generated observations.
    # Preserve all evidence including healthy counter-evidence.
    return {"evidence": sorted(state["observations"], key=lambda row: row["id"])}


def rank(state: State) -> State:
    by_service = {row["service"]: row for row in state["evidence"]}
    user, order, notify = (
        by_service.get(name) for name in ("user-service", "order-service", "notification-service")
    )
    causes: list[Hypothesis] = []

    def failed(row: Evidence | None) -> bool:
        return row is not None and (row["status"] is None or row["status"] >= 500)

    def healthy(row: Evidence | None) -> bool:
        return row is not None and row["status"] is not None and 200 <= row["status"] < 300

    if user and failed(user):
        correlated = bool(
            order and order["status"] == 502 and order["error_code"] == "UPSTREAM_SERVICE_ERROR"
        )
        causes.append(
            {
                "id": "user-dependency",
                "title": "User lookup dependency failure",
                "score": 95 if correlated else 75,
                "explanation": (
                    "User business lookup failed and checkout reported an upstream-service error. "
                    "This supports a dependency failure; the probes are contemporaneous, "
                    "not a verified distributed trace."
                    if correlated
                    else "The user-service business probe failed; checkout dependency impact is not confirmed."
                ),
                "evidence_ids": [user["id"]] + ([order["id"]] if correlated and order else []),
                "next_step": "Inspect user-service application logs and recover the failing dependency.",
            }
        )

    if order and failed(order):
        if order["status"] != 502 and healthy(user):
            causes.append(
                {
                    "id": "checkout-service",
                    "title": "Checkout service failure",
                    "score": 85,
                    "explanation": "Checkout failed while user lookup succeeded; this narrows the investigation to checkout.",
                    "evidence_ids": [order["id"]] + ([user["id"]] if user else []),
                    "next_step": "Inspect order-service exceptions and recent configuration changes.",
                }
            )
        elif not any(cause["id"] == "user-dependency" for cause in causes):
            causes.append(
                {
                    "id": "checkout-uncertain",
                    "title": "Checkout dependency or transport failure",
                    "score": 45,
                    "explanation": "Checkout failed without a directly failed user probe; the cause remains uncertain.",
                    "evidence_ids": [order["id"]] + ([user["id"]] if user else []),
                    "next_step": "Collect request-level traces and repeat the dependency probe.",
                }
            )

    if notify and failed(notify):
        checkout_ok = healthy(order)
        causes.append(
            {
                "id": "notification-service",
                "title": "Notification service degradation",
                "score": 85 if checkout_ok else 70,
                "explanation": (
                    "Notification probe failed while checkout succeeded. Order-service treats notifications "
                    "as best effort; do not label this a checkout outage."
                    if checkout_ok
                    else "Notification probe failed, but checkout also failed or is unknown; separate the symptoms."
                ),
                "evidence_ids": [notify["id"]] + ([order["id"]] if order else []),
                "next_step": "Inspect notification worker and delivery queue; verify order status separately.",
            }
        )

    causes.sort(key=lambda item: (-item["score"], item["id"]))
    return {"hypotheses": causes}


def review(state: State) -> State:
    choice = interrupt(
        {
            "message": "Select or reject one evidence-backed hypothesis.",
            "hypotheses": state["hypotheses"],
        }
    )
    return {"review": choice}


def report(state: State) -> State:
    choice = state.get("review", {"decision": "no_hypothesis", "hypothesis_id": "", "note": ""})
    selected = next((h for h in state["hypotheses"] if h["id"] == choice["hypothesis_id"]), None)
    status = choice["decision"]
    evidence = state["evidence"]
    failed = [
        f"{e['service']}: {e['status'] if e['status'] is not None else 'transport failure'}"
        for e in evidence
        if e["status"] is None or e["status"] >= 500
    ]
    if status == "confirmed" and selected:
        summary = f"Reviewer selected: {selected['title']}. {selected['explanation']}"
        next_step = selected["next_step"]
        citations = selected["evidence_ids"]
    elif status == "rejected":
        summary = "Reviewer rejected the current hypotheses; root cause remains unresolved."
        next_step = "Collect additional evidence and rerun the investigation."
        citations = [e["id"] for e in evidence]
    else:
        summary = "No supported failure hypothesis from the supplied probes. This is not proof of system-wide health."
        next_step = "Keep monitoring and collect more context if symptoms persist."
        citations = [e["id"] for e in evidence]
    return {
        "report": {
            "status": status,
            "source": state["source"],
            "scenario": state["scenario"],
            "summary": summary,
            "observed_failures": failed,
            "evidence_ids": citations,
            "review_note": choice.get("note", ""),
            "recommended_next_step": next_step,
            "limitations": "Rule scores are not calibrated probabilities. No automatic remediation, production telemetry, or persistent incident records.",
        }
    }


def next_node(state: State) -> str:
    return "review" if state["hypotheses"] else "report"


def make_graph(checkpointer: Any = None) -> Any:
    graph = StateGraph(State)
    graph.add_node("planner", planner)
    graph.add_node("evidence", collect)
    graph.add_node("rank", rank)
    graph.add_node("review", review)
    graph.add_node("report", report)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "evidence")
    graph.add_edge("evidence", "rank")
    graph.add_conditional_edges("rank", next_node, {"review": "review", "report": "report"})
    graph.add_edge("review", "report")
    graph.add_edge("report", END)
    return graph.compile(checkpointer=checkpointer if checkpointer is not None else InMemorySaver())
