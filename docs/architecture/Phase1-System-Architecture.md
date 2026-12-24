# OpsPilot AI — Phase 1: System Architecture

*Builds on Phase 0. Constraint: ₹0 cost. Everything below must run on a laptop via Docker Compose.*

---

## 1. Architecture Overview

Six layers, each replaceable independently:

1. **Toy microservice ecosystem** — real services, real failures.
2. **Observability collectors** — open-source stand-ins for CloudWatch.
3. **Ingestion interface** — the one boundary that matters for portability.
4. **Backend API** — FastAPI + Postgres, owns incidents, users, RBAC.
5. **Agent orchestration** — LangGraph, the investigation brain.
6. **Frontend dashboard** — Next.js, where humans watch and confirm.

The diagram above shows the flow. The important design principle: **layers 1-3 could be deleted and replaced with real AWS services tomorrow, and layers 4-6 would not need to change a single line.** That's the whole portability story, and it's enforced by one interface, not by discipline.

---

## 2. Toy Microservice Ecosystem — Design

### 2.1 Services

| Service | Responsibility | Realistic failure modes it can exhibit |
|---|---|---|
| User Service | Auth-adjacent user lookups, profile data | Auth failures (bad token validation), DB connection exhaustion |
| Order Service | Create/read orders, calls User + Notification | High latency, 500 spikes, timeout cascades from downstream calls |
| Notification Service | Sends (fake) emails/SMS via a queue | Queue backlog/failures, memory leak in the worker |
| Recommendation Service | Returns product recommendations (dummy ML call) | Slow inference (simulated), crash-and-restart loops |

Each is a small FastAPI app, containerized, calling each other over HTTP (Order → User, Order → Notification), so real cross-service incidents (e.g., Order Service degrades because Notification Service is backed up) actually happen — this is the thing that makes the agents' correlation work meaningful instead of scripted.

### 2.2 Fault Injection Design

Each service exposes an internal, non-production endpoint (`/__chaos/inject`) guarded so it only works when `CHAOS_MODE=true`. This is your controlled incident generator — a **Chaos Controller** (a small standalone service or a CLI script) calls these endpoints to trigger:

- **Memory leak**: a background task that appends to a list without bound for N minutes, then self-heals — you watch real memory metrics climb.
- **DB connection failure**: closes/exhausts the connection pool deliberately for a window.
- **High latency**: injects `asyncio.sleep()` proportional to a configured distribution on a percentage of requests.
- **API timeouts**: a downstream call is made to hang past the caller's timeout.
- **Service crash**: process exits, relies on Docker's restart policy — gives you real "service unavailable then recovering" data.
- **Increased 500 rate**: a percentage of requests deliberately raise an unhandled exception.
- **Queue failures**: the Notification worker stops consuming for a window, producing backlog.
- **Auth failures**: token validation deliberately rejects valid tokens for a window (simulates a bad deploy of an auth change — this is a *great* one for the GitHub/deploy-correlation story).

**Why build it this way instead of a log generator script:** a Python script that writes fake log lines to a file is obviously fake and any interviewer will see through it in one question. A real FastAPI service under real `locust`/`k6` load, with a real memory leak that shows up in real `docker stats` and real Prometheus metrics, is a genuinely defensible "I generated realistic incident data" story — and it doubles as your load-testing surface (Section 9).

### 2.3 Load Generation

A `locust` (free, Python) load profile continuously hits the 4 services at a baseline rate, so metrics have a believable "normal" baseline for anomaly detection to be meaningful against. Chaos injection happens *on top of* this baseline traffic, not in a vacuum.

---

## 3. Observability Collectors — Local Stack, Mapped to AWS

| Local (₹0) | Purpose | AWS equivalent (future swap) |
|---|---|---|
| Prometheus | Metrics scrape/storage | CloudWatch Metrics |
| Grafana | Metrics/log visualization (used by *you*, not the AI) | CloudWatch Dashboards |
| Loki | Log aggregation | CloudWatch Logs |
| OpenTelemetry Collector | Traces + unified telemetry pipeline | AWS Distro for OpenTelemetry (ADOT) → X-Ray |
| Redis Streams (or a lightweight queue) | Event bus for "something changed" signals | EventBridge |
| MinIO | Object storage (postmortem exports, artifacts) | S3 |

This table is the actual deliverable of "portability" — you're not claiming portability, you're showing the specific 1:1 swap for every component, which is exactly what a Staff Engineer would ask you to produce in a design review.

Each of these already speaks a fairly standard protocol (Prometheus exposition format, OTLP for traces), which is *why* the swap is realistic and not hand-wavy — CloudWatch and X-Ray both have adapters that speak these same formats.

---

## 4. Ingestion Interface — The Portability Boundary

This is a thin Python interface layer inside the backend, e.g.:

```python
class TelemetryBackend(Protocol):
    async def get_logs(self, service: str, start: datetime, end: datetime) -> list[LogEntry]: ...
    async def get_metrics(
        self, service: str, metric: str, start: datetime, end: datetime
    ) -> list[MetricPoint]: ...
    async def get_traces(self, trace_id: str) -> Trace: ...


class LocalTelemetryBackend(TelemetryBackend):
    # queries Loki + Prometheus HTTP APIs directly
    ...


class CloudWatchTelemetryBackend(TelemetryBackend):
    # future: boto3 calls to CloudWatch Logs Insights / GetMetricData
    ...
```

Every agent that needs telemetry depends on `TelemetryBackend`, injected via FastAPI's dependency injection — never on Loki or Prometheus directly. This single interface is what makes "swap to AWS with minimal changes" a true statement instead of a slogan. **This is the one architectural decision I'd defend hardest in an interview if I were you** — it's small, it's concrete, and it's the correct way to answer "but is this really portable."

---

## 5. Agent Orchestration — Designed for Extensibility

### 5.1 The four agents (v1)

- **Planner Agent** — given an incident (service, symptom, time window), decides what evidence is needed and in what order; produces a plan, not prose.
- **Evidence Agent** — one agent, multiple tools: `get_logs`, `get_metrics`, `get_traces`, `get_recent_deploys`, `get_recent_commits`. Gathers and normalizes evidence per the Planner's request.
- **Root Cause Agent** — takes gathered evidence + retrieved similar past incidents (via pgvector), produces ranked hypotheses with confidence scores and citations back to specific evidence items.
- **Report Generation Agent** — turns the confirmed timeline + root cause into a structured postmortem draft.

### 5.2 Why LangGraph, and how the graph is shaped for extension

LangGraph models the pipeline as a **state graph**, not a fixed call chain — this is exactly what makes the "add agents later without a major redesign" requirement achievable, *if* the state schema is designed generically now. The key design decision:

The shared graph state carries an **evidence bag** keyed by evidence type, not by agent name:

```python
class InvestigationState(TypedDict):
    incident: IncidentContext
    plan: list[EvidenceRequest]  # what to gather, from Planner
    evidence: dict[
        str, EvidenceBundle
    ]  # e.g. "logs", "metrics", "deploys", "github_commits" — extensible
    hypotheses: list[RootCauseHypothesis]
    report_draft: str | None
    retries: dict[str, int]
```

Because `evidence` is a dict keyed by evidence *type* rather than a fixed set of fields, adding a **GitHub Agent** later is: (1) add a new node that writes `evidence["github"]`, (2) add a conditional edge from Planner so it's invoked when relevant, (3) the Root Cause Agent already reads from the `evidence` dict generically and doesn't need to change. Same story for a future **Historical Memory Agent** (writes `evidence["similar_incidents"]`) or **Reflection Agent** (reads `hypotheses` + human feedback, writes to a `retries`/`confidence_adjustments` field and can trigger a re-plan edge back to the Planner).

This is the extensibility answer to your Section 1 requirement: **the graph is designed so new agents are new nodes that read/write named slots in a shared, loosely-typed state — not new positional arguments in a fixed function signature.**

### 5.3 Orchestration graph (v1)

```mermaid
flowchart TD
    Start([Incident created]) --> Planner[Planner agent]
    Planner --> Evidence[Evidence agent]
    Evidence -->|retry on tool failure| Evidence
    Evidence --> RootCause[Root cause agent]
    RootCause --> HumanCheck{Engineer confirms hypothesis?}
    HumanCheck -->|rejected, more evidence needed| Planner
    HumanCheck -->|confirmed| Report[Report generation agent]
    Report --> End([Postmortem draft ready])
```

The `HumanCheck` node is not an agent — it's a graph interrupt where LangGraph pauses for human input (the engineer confirming/rejecting in the UI), which is itself a "Reflection Agent" precursor: today a human closes the loop, later an automated Reflection Agent can sit at that same edge and decide whether to auto-accept, ask for more evidence, or escalate to a human — again, no redesign, just a new node at an existing edge.

### 5.4 Cross-cutting requirements per agent (all four, no exceptions)

- **Structured output**: every agent returns a Pydantic model, not free text — this is what makes retries, evaluation, and the eval-set metric from Phase 0 possible at all.
- **Tool calling**: agents call typed tools (`get_logs(service, window)`), never receive raw blobs pasted into a prompt by hand.
- **Retry logic**: exponential backoff, max 3 attempts, and a defined degraded-output behavior (return partial evidence with a `confidence: low` flag rather than crash the whole investigation).
- **Observability**: every agent invocation writes an `AgentRun` row (inputs, outputs, tokens, latency, retry count) — this is your "observability" story for the AI layer specifically, distinct from the infra observability stack in Section 3.

---

## 6. Incident Investigation Sequence

```mermaid
sequenceDiagram
    participant Chaos as Chaos Controller
    participant Svc as Toy microservices
    participant Obs as Observability stack
    participant API as Backend API
    participant Graph as LangGraph pipeline
    participant Eng as Engineer (UI)

    Chaos->>Svc: Inject fault (e.g. DB pool exhaustion)
    Svc->>Obs: Emit logs, metrics, traces
    Eng->>API: Create incident (service, symptom)
    API->>Graph: Start investigation
    Graph->>Obs: Query logs/metrics/traces (via ingestion interface)
    Graph->>API: Query recent deploys/commits
    Graph->>API: pgvector similarity search (past incidents)
    Graph-->>API: Ranked hypotheses + citations
    API-->>Eng: Display hypotheses with evidence
    Eng->>API: Confirm root cause
    API->>Graph: Resume graph (Report agent)
    Graph-->>API: Postmortem draft
    API-->>Eng: Editable postmortem
```

---

## 7. Security Considerations

- **AuthN**: JWT with short-lived access tokens + refresh tokens; passwords hashed with bcrypt/argon2.
- **AuthZ**: RBAC enforced in the service layer (a dependency/decorator checked on every route), never trusted from the frontend alone — a classic "explain how you'd break your own system" interview question you want a real answer to.
- **Secrets**: `.env` files, never committed; a `.env.example` documents required vars. Design the secrets *access pattern* (a `SecretsProvider` interface) the same way as `TelemetryBackend` — local env vars now, AWS Secrets Manager later, same interface.
- **Chaos endpoints**: `/__chaos/*` routes must be hard-disabled unless `CHAOS_MODE=true` — call this out explicitly in the design doc and in code comments, because "how do you make sure a debug/chaos endpoint never ships to a real environment" is exactly the kind of production-safety question this project should be able to answer.
- **Multi-tenancy boundary**: even in v1's simple RBAC, design incident/service queries to always filter by `organization_id` at the query layer (not just the API layer) — this is the seed of real tenant isolation for v3.

---

## 8. Scaling Strategy (design-level, not load-bearing at ₹0)

- **Backend**: FastAPI is stateless by design here — horizontal scaling is "run more containers behind a load balancer" (locally: multiple Compose replicas behind Nginx/Traefik; later: ECS/ALB, no code change).
- **Agent pipeline**: the natural scaling unit is per-incident — each LangGraph run is independent, so a queue-backed worker model (Celery workers pulling "investigate this incident" jobs) lets you scale investigation throughput separately from API request throughput. This also happens to be the natural place to introduce backpressure if many incidents fire at once (a real production concern worth being able to discuss).
- **Database**: Postgres read replicas for the incident-search/history read path once/if it becomes a bottleneck; write path (incidents, agent runs) stays on the primary.
- **Vector search**: pgvector is fine at this project's scale; the documented v3 upgrade path is OpenSearch/a dedicated vector DB if the historical incident corpus grows large — worth naming even though you won't build it, because knowing *when* to outgrow pgvector is the actual skill being tested.

---

## 9. Deployment Strategy

- **v1**: single `docker-compose.yml` bringing up all toy services, observability stack, Postgres, backend, frontend, and the Chaos Controller — one command, fully offline-capable.
- **CI**: GitHub Actions runs lint + tests + a `docker compose build` on every PR — free tier is generous enough for this.
- **v2 IaC story**: Terraform modules for ECS + RDS + ALB, run through `terraform plan` (and briefly `apply`/`destroy` once to prove it, per the ₹0 constraint) — the deliverable is a reviewable, correct Terraform module, not a persistently running AWS bill.

---

## 10. Monitoring & Observability Strategy (of the platform itself, not just the toy services)

Two distinct observability stories, and it's worth keeping them explicitly separate in interviews:
1. **Infra observability** (Section 3): watching the toy microservices to generate incident data for the AI to investigate.
2. **AI/system observability** (Section 5.4's `AgentRun` log + structured logging in the backend): watching *OpsPilot itself* — agent latency, retry rates, hypothesis accuracy over the eval set, API error rates. This is what you'd actually put in a Grafana dashboard titled "OpsPilot health," separate from the dashboard showing the toy services' health.

---

## 11. Testing Strategy

- **Unit tests**: service layer, repository layer, individual agent logic with mocked tool calls.
- **Integration tests**: full LangGraph run against the toy services with a known injected fault, asserting the correct root cause is in the top-2 hypotheses — this doubles as your eval harness from Phase 0.
- **Load tests**: `locust`/`k6` against the toy services (dual purpose: proves the platform handles load, *and* generates the realistic baseline traffic from Section 2.3).
- **Chaos-in-CI (stretch)**: a scheduled GitHub Action that spins up the stack, injects a fault, and asserts the pipeline produces a hypothesis within an SLA — a genuinely strong thing to show in an interview if time allows.

---

## 12. Future Improvements (carried from Phase 0, now architecture-aware)

- Swap `LocalTelemetryBackend` → `CloudWatchTelemetryBackend` (interface already supports it, Section 4).
- Add GitHub/Historical Memory/Reflection agents as new graph nodes (Section 5.2 explains exactly where they plug in).
- Move agent execution to Celery workers for real throughput scaling (Section 8).
- Terraform-validated AWS deployment (Section 9).

---

**Before we move to Phase 2 (database schema) — two decisions I want your explicit sign-off on:**

1. **Evidence-bag state design** (Section 5.2) is the main "extensibility without redesign" mechanism. Are you comfortable with this loosely-typed dict-of-evidence approach, or would you rather I design stricter per-agent-typed state now (more type safety, less flexible to extend)?
2. For the toy microservices — do you want them written in the same stack as the main backend (Python/FastAPI, simplest to maintain) or would polyglot services (e.g., one in Node) add a deliberate "realistic heterogeneous system" story worth the extra complexity?
