"""Run with: python -m uvicorn demo.app:app --host 127.0.0.1 --port 8080"""

from __future__ import annotations

import os
import threading
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from langgraph.types import Command
from pydantic import BaseModel, Field

from .engine import Evidence, make_graph
from .observations import SCENARIOS, fixture, probe_local

app = FastAPI(title="OpsPilot local incident review")
graph = make_graph()
lock = threading.RLock()
runs: OrderedDict[str, str] = OrderedDict()
max_runs = 50
live_enabled = os.environ.get("OPSPILOT_ENABLE_LOCAL_PROBE") == "1"


class InvestigationRequest(BaseModel):
    scenario: str = Field(min_length=1, max_length=40)


class ReviewRequest(BaseModel):
    run_id: str = Field(min_length=32, max_length=32)
    decision: Literal["confirmed", "rejected"]
    hypothesis_id: str = Field(min_length=1, max_length=60)
    note: str = Field(default="", max_length=250)


def create_run(scenario: str, source: str, observations: list[Evidence]) -> dict:
    with lock:
        run_id = uuid.uuid4().hex
        config = {"configurable": {"thread_id": run_id}}
        result = graph.invoke(
            {"scenario": scenario, "source": source, "observations": observations}, config
        )
        runs[run_id] = "review" if "__interrupt__" in result else "done"
        while len(runs) > max_runs:
            old, _ = runs.popitem(last=False)
            graph.checkpointer.delete_thread(old)
        return {
            "run_id": run_id,
            "status": runs[run_id],
            **{k: v for k, v in result.items() if not k.startswith("__")},
        }


@app.get("/", response_class=FileResponse)
def home() -> FileResponse:
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/api/scenarios")
def scenarios() -> dict:
    return {
        "fixtures": [{"id": key, "title": value} for key, value in SCENARIOS.items()],
        "local_probe_enabled": live_enabled,
    }


@app.post("/api/investigate")
def investigate(request: InvestigationRequest) -> dict:
    if request.scenario == "live":
        if not live_enabled:
            raise HTTPException(403, "Local probes require OPSPILOT_ENABLE_LOCAL_PROBE=1")
        try:
            observations = probe_local()
        except (ValueError, httpx.RequestError) as exc:
            raise HTTPException(503, "Local toy services unavailable or not recognized") from exc
        return create_run("live", "local_http_probe", observations)
    if request.scenario not in SCENARIOS:
        raise HTTPException(400, "Unknown scenario")
    return create_run(request.scenario, "synthetic_fixture", fixture(request.scenario))


@app.post("/api/review")
def review(request: ReviewRequest) -> dict:
    with lock:
        if request.run_id not in runs:
            raise HTTPException(404, "Investigation not found or expired")
        if runs[request.run_id] != "review":
            raise HTTPException(409, "Investigation is not awaiting review")
        config = {"configurable": {"thread_id": request.run_id}}
        state = graph.get_state(config).values
        if request.hypothesis_id not in {h["id"] for h in state["hypotheses"]}:
            raise HTTPException(422, "Hypothesis does not belong to this investigation")
        result = graph.invoke(Command(resume=request.model_dump(exclude={"run_id"})), config)
        runs[request.run_id] = "done"
        return {
            "run_id": request.run_id,
            "status": "done",
            **{k: v for k, v in result.items() if not k.startswith("__")},
        }
