# OpsPilot incident review lab

A narrowly scoped, runnable incident investigation milestone, not the full production platform. It uses the repository's existing toy microservices, FastAPI, a real LangGraph orchestration graph and a browser UI. No paid services, cloud APIs, LLM keys, or customer data.

## Quickstart (Python 3.12)

From the repository root:

```bash
python -m pip install -r demo/requirements.txt
python -m uvicorn demo.app:app --host 127.0.0.1 --port 8080
```

Open http://127.0.0.1:8080. Choose a labelled synthetic scenario, investigate, study the observations and ranked hypotheses, select a candidate, confirm or reject, and export the report as JSON. The interface never performs remediation. Keep the dashboard bound to loopback: no authentication or user isolation is implemented in this lab.

## Real local HTTP failure experiment

No Docker needed. Run while in the repository root (the dashboard can be stopped):

```bash
python -m demo.live_lab --scenario user-outage --review
python -m demo.live_lab --scenario checkout-outage --review
python -m demo.live_lab --scenario notification-outage --review
python -m demo.live_lab --scenario healthy
```

The lab spawns three of the existing toy services on temporary loopback ports, verifies their identities via health endpoints, injects a safe and time-limited HTTP 500 fault if applicable, makes business endpoint calls using fictional data, collects observed HTTP results, and terminates only those child processes. It does not contact production services. The `--review` argument lets the person running the command choose a hypothesis and confirmation/rejection. Without it the graph waits for review, rather than auto-confirming.

Optional: the dashboard can also investigate already-running local toy services on ports 8001/8002/8003 (no fault is injected by the dashboard). First run the local toy services yourself, then enable `OPSPILOT_ENABLE_LOCAL_PROBE=1` in the shell before starting the dashboard (Windows Anaconda Prompt: `set OPSPILOT_ENABLE_LOCAL_PROBE=1`; bash: `export OPSPILOT_ENABLE_LOCAL_PROBE=1`). This probe makes synthetic order/notification calls after checking service identities; do not expose it on a public network.

## Architecture

```
Labelled fixture OR real local HTTP business probes
  -> Planner (list investigation steps)
  -> Evidence (preserve observations, including healthy counter-evidence)
  -> Rank (deterministic rules, evidence IDs, next steps)
  -> Review (LangGraph interrupt + human confirm/reject)
  -> Report (evidence-cited draft; no automatic action)
```

FastAPI exposes investigation and review endpoints. The graph uses the in-memory checkpoint saver and separate run IDs; maximum 50 retained runs. The static dashboard presents the API output rather than precomputed screenshots. Scores are transparent heuristics, not ML confidence. The real lab evidence is contemporaneous independent HTTP probes, not a distributed trace.

## Verification

Run:
```bash
python -m unittest demo.test_demo -v
python -m unittest demo.test_live_lab -v
```

Local verification using Python 3.12: seven API/graph integration tests passed. Four separate fault lab scenarios passed against real loopback toy services:

| Scenario | User lookup | Checkout | Notification | Highest-ranked hypothesis |
| --- | --- | --- | --- | --- |
| User failure | 500 | 502 | 202 | User dependency failure |
| Checkout failure | 200 | 500 | 202 | Checkout service failure |
| Notification failure | 200 | 201 | 500 | Notification degradation |
| Healthy probes | 200 | 201 | 202 | No supported failure hypothesis |

For each failure scenario, the graph resumed only after a test-provided review decision; test review is not an actual incident operator's approval. The benchmark table is functional verification, not production reliability or performance evidence.

## Limits and remaining original scope

- Existing original Phase 0–4 design and source are retained; the original backend now implements a local auth/RBAC/session/logout and database-backed incident investigation milestone. Its authenticated console is separate from this standalone lab. The full Next.js dashboard remains incomplete.
- The original backend offers real PostgreSQL LangGraph checkpoints as an opt-in mode as well as deterministic replay in memory mode. The original backend also supports local hashed-token pgvector history search. It is non-semantic.
- Live observability adapters for Loki, Prometheus, traces and deployments, and production evidence correlation are not implemented. The original authenticated backend can capture real local HTTP probe evidence. This experiment captures HTTP responses only; no claim is made of tracing across the requests.
- Deterministic rules replace LLM reasoning; planner/evidence/rank/report graph nodes are working, but no general-purpose autonomous LLM agents or general incident diagnosis.
- No production data, authentication, access control, real remediation, or production cloud deployment. Recommendation service is not needed by this checkout experiment.
- The full Docker stack is not tested here. GitHub Actions passed the standalone browser smoke; local Chromium binary installation was blocked.
