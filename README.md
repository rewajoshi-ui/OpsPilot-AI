# OpsPilot AI

AI-powered incident response and root cause analysis platform. A
multi-agent system (LangGraph) investigates incidents across a real toy
microservice ecosystem, correlates logs/metrics/deploys, proposes ranked
root-cause hypotheses with cited evidence, and drafts a postmortem —
reducing the manual correlation work that eats the first 15 minutes of
every on-call page.

**Hard constraint: ₹0.** Every piece of this stack is free-tier,
self-hosted, or locally runnable via Docker Compose. See
[`docs/architecture/Phase0-Product-Design.md`](docs/architecture/Phase0-Product-Design.md)
for why, and the full design rationale below.

## Working incident-review lab

A runnable local milestone now demonstrates evidence-backed incident investigation with the actual toy-service HTTP dependency chain, deterministic LangGraph ranking, a human review checkpoint, and an interactive browser report. It is separate from the unfinished production-oriented backend and needs neither Docker nor paid APIs.

```bash
python -m pip install -r demo/requirements.txt
python -m uvicorn demo.app:app --host 127.0.0.1 --port 8080
```

Open http://127.0.0.1:8080 for the labelled fixture dashboard, or run
`python -m demo.live_lab --scenario user-outage --review` to inject and observe
a real fault in isolated local toy-service processes. See [the lab documentation](demo/README.md)
for tested results, safety limits, and exactly what is still unfinished.

## Status

🚧 **Original platform auth milestone implemented; toy services and local incident-review lab operational.**
The original FastAPI backend now supports SQL-backed login, single-use refresh rotation, `/auth/me`, logout, current DB-role checks, tenant-scoped management routes, a persisted incident-review API, local HTTP probe capture and tenant-scoped pgvector history search. An integrated browser console at `/incident-console` reads and writes the actual API. Authentication still needs production hardening (rate limits, password reset/MFA, operational security review). The local lab is separate and is not authenticated. All four
toy services (Section below) are implemented with real business logic,
structured logging, request IDs, and fault injection.

## Architecture at a glance

| Layer | What it is | Docs |
|---|---|---|
| Toy microservice ecosystem | 4 real FastAPI services with injectable failure modes | [Phase 1 §2](docs/architecture/Phase1-System-Architecture.md#2-toy-microservice-ecosystem--design) |
| Observability | Prometheus + Loki + OpenTelemetry Collector + Grafana (local stand-ins for CloudWatch/X-Ray) | [Phase 1 §3](docs/architecture/Phase1-System-Architecture.md#3-observability-collectors--local-stack-mapped-to-aws) |
| Backend API | FastAPI, Postgres + pgvector, JWT auth, permission-based RBAC | [Phase 3](docs/architecture/Phase3-API-Contracts.md) |
| Agent orchestration | LangGraph — Planner, Evidence, Root Cause, Report agents, with checkpoint/resume | [Phase 1 §5](docs/architecture/Phase1-System-Architecture.md#5-agent-orchestration--designed-for-extensibility), [Phase 4](docs/architecture/Phase4-Checkpointing.md) |
| Frontend | Next.js dashboard | — |

Full design history, in order, with the reasoning and tradeoffs behind
every decision:

1. [Phase 0 — Product & System Design](docs/architecture/Phase0-Product-Design.md)
2. [Phase 1 — System Architecture](docs/architecture/Phase1-System-Architecture.md)
3. [Phase 2 — Database Schema](docs/architecture/Phase2-Database-Schema.md)
4. [Phase 3 — API Contracts](docs/architecture/Phase3-API-Contracts.md)
5. [Phase 4 — LangGraph Checkpointing](docs/architecture/Phase4-Checkpointing.md)

## Repository layout

```
opspilot-ai/
├── backend/                  FastAPI + LangGraph investigation pipeline
│   ├── alembic/                migrations (env.py wired to Settings + async engine)
│   └── src/opspilot/
│       ├── api/                 versioned route layer (api/v1/...)
│       ├── core/                 config, logging, middleware, error handling, pagination
│       ├── db/                   SQLAlchemy engine/session, declarative Base, Redis client
│       ├── domain/models/         ORM models — the Phase 2 schema as SQLAlchemy classes
│       ├── schemas/               shared Pydantic response/error/pagination models
│       ├── services/              business logic — Organization/User/Project/Service Registry
│       ├── repositories/          the only layer that speaks SQLAlchemy directly
│       └── agents/                LangGraph nodes, state, checkpointing (placeholder until Agent Intelligence)
├── demo/                      Runnable incident-review lab (FastAPI, LangGraph, browser UI)
├── frontend/                  Next.js dashboard (original skeleton)
├── toy-services/            4 independent FastAPI services (Phase 1 §2) — see "Toy Microservice Ecosystem" below
│   ├── user-service/           profiles, account status, preferences
│   ├── order-service/          orders — calls user-service + notification-service for real
│   ├── notification-service/   fake email/SMS via an in-process queue + worker
│   └── recommendation-service/ deterministic recommendations, no ML
├── infra/
│   ├── observability/         Prometheus, Loki, OTel Collector, Grafana config
│   └── terraform/              reserved for v2 AWS deployment
├── docs/architecture/        every design-phase doc, in order
├── scripts/                  dev scripts (wait-for-postgres, db seeding)
├── tests/integration/        cross-service / end-to-end tests
└── docker-compose.yml        the entire local stack, one command
```

## Toy Microservice Ecosystem

Four independently deployable FastAPI services that generate real,
correlatable traffic and failures for future observability/agent work to
investigate (Phase 1, Section 2) — not a second CRUD demo. Each has its
own `pyproject.toml`, Dockerfile, in-memory fake data, structured
(structlog) logging, request-ID middleware, a consistent JSON error
envelope, and a `/__chaos/inject` fault-injection endpoint.

| Service | Port | Responsibilities |
|---|---|---|
| `user-service` | 8001 | User profile lookup, account status, preferences (get/update) |
| `order-service` | 8002 | Order creation, lookup, history — **calls user-service and notification-service over real HTTP** |
| `notification-service` | 8003 | Fake email/SMS "delivery" via an in-process async queue + background worker, delivery status lookup |
| `recommendation-service` | 8004 | Deterministic product recommendations (no ML/LLM) + interaction history |

**Service communication:** `order-service` is the one service that calls
its siblings for real — it calls `user-service` to validate the user
exists before creating an order (a 404 there becomes a 404 on the order),
and best-effort calls `notification-service` to send a confirmation (a
failure there is logged, not fatal — the order still succeeds). This is
what makes a fault injected into `user-service` or `notification-service`
show up as a *real, correlatable* problem in `order-service`, instead of
a scripted one. Every service also resolves its siblings by Docker
Compose hostname (`http://user-service:8001`, etc. — see `.env.example`),
the same mechanism a real service mesh would use.

**Fault injection** (local development only, guarded by `CHAOS_MODE`):

```bash
curl -X POST http://localhost:8002/__chaos/inject \
  -H "Content-Type: application/json" \
  -d '{"fault_type": "latency", "latency_ms": 2000, "duration_seconds": 60}'
```

Supported `fault_type` values: `latency` (adds delay), `http_500` (fails
every request), `timeout` (hangs before responding), `random_failure`
(fails a configurable fraction of requests). `GET /__chaos/status` shows
what's currently active; `DELETE /__chaos/inject` clears it early. Health
checks and the chaos endpoints themselves are always exempt, so a fault
can never make a service look permanently dead or make itself
un-clearable.

## Database migrations

The schema lives as SQLAlchemy models under `backend/src/opspilot/domain/models/`
and as Alembic migrations under `backend/alembic/versions/`. With Postgres
running (`make up`, or just the `postgres` service):

```bash
make migrate           # apply all migrations
make migrate-history   # see what's applied
make migrate-down      # roll back one step
```

## Getting started

Requires: Docker + Docker Compose, [uv](https://docs.astral.sh/uv/), Node 20+.

```bash
cp .env.example .env          # fill in real values (JWT secret, etc.)
make install                  # uv sync + npm install
make pre-commit-install       # git hooks: ruff, mypy, basic hygiene
make up                       # docker compose up --build — the whole stack
```

The API no longer permits unauthenticated organization provisioning. After migration, create a local organization and administrator with the operator-only CLI (password prompted securely, never a command argument):

```bash
cd backend
uv run python -m opspilot.bootstrap --org "Demo Company" --email admin@example.com --demo
```

Use `/api/v1/auth/login` with your email, password and optional organization UUID, then send the access token as `Authorization: Bearer <token>`. If an email belongs to multiple organizations, `org_id` is required. See [auth verification and limitations](docs/AUTH-MILESTONE.md). After the backend starts, open http://localhost:8000/incident-console, sign in, choose the seeded Toy Commerce project and order-service, create an incident, investigate the labelled fixture, review, then export the report. The incident UUID can be loaded again after re-login. Set `CHECKPOINT_BACKEND=postgres` before starting the original backend for durable LangGraph checkpoints. Keep the same checkpoint backend for an incident until review is complete. See [the integrated walkthrough](docs/INCIDENT-MILESTONE.md).

Once running:
- Backend health check: http://localhost:8000/api/v1/health
- Toy services: user (8001), order (8002), notification (8003), recommendation (8004) — each has `/health` and `/docs`
- Frontend: http://localhost:3001
- Grafana: http://localhost:3000 (anonymous admin access, local only)
- Prometheus: http://localhost:9090

```bash
make lint         # ruff check
make format       # ruff format
make typecheck    # mypy --strict
make test         # pytest
```

Run `make help` for the full command list.

## Development Phases

This project is built one phase at a time, never as a single code dump —
see the design-phase docs for why. Each phase leaves the repository
runnable, tested, and commit-able before the next one starts.

- Foundation ✅ — monorepo skeleton, tooling, middleware, error handling, pagination, Alembic wiring, Redis client, LangGraph placeholder
- Data Layer ✅ — Phase 2 schema as SQLAlchemy models, first migration, repository layer
- Platform Services ✅ — Organization/User/Project/Service Registry CRUD, service layer, DI
- Authentication ✅ (local milestone) — persisted sessions, login/refresh/me/logout and admin/engineer tenant-scoped management RBAC; no production hardening claim
- **Toy Microservice Ecosystem** ✅ — user/order/notification/recommendation services, cross-service calls, fault injection *(current)*
- **Persisted incident API and authenticated console** ✅ — tenant-scoped synthetic evidence, memory replay or real PostgreSQL checkpoints, human review and SQL report (local milestone)
- **Historical similarity + live local probes** ✅ — deterministic hashed-token pgvector retrieval and admin-only local HTTP evidence capture
- **Local incident-review lab** ✅ — real local HTTP fault tests, LangGraph ranking, human review, report export (bounded demo)
- Observability — OTel instrumentation in every service
- Agent Intelligence — LangGraph agents + checkpointing (Phase 4)
- Frontend — the actual incident dashboard
- Cloud Deployment — Terraform, AWS validation (v2, reserved)

## Why these tools

- **uv, not pip/poetry**: single lockfile across a multi-package monorepo (backend + 4 toy services), fast enough that CI and local dev loops don't wait on it.
- **Ruff, not flake8+black+isort**: one tool, one config, does what three used to.
- **Strict mypy**: a project meant to demonstrate production discipline should have a type checker that's actually enforcing something.
- **structlog**: structured logs from day one — required for the `agent_runs`-style observability this whole product is about (see Phase 1 §5.4/§10).
- **Make, not Taskfile**: see the comment at the top of the `Makefile` — revisit if the task graph outgrows it.
