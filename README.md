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

## Status

🚧 **Platform Services complete.** Organization, User, Project, and
Service Registry CRUD are live under `/api/v1`, backed by a real service
layer over the Data Layer's repositories. Still no authentication (these
endpoints are unauthenticated by design, pending the Authentication
phase), incidents API, or agents.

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
├── frontend/                  Next.js dashboard
├── toy-services/            4 independent FastAPI services (Phase 1 §2)
│   ├── user-service/
│   ├── order-service/
│   ├── notification-service/
│   └── recommendation-service/
├── infra/
│   ├── observability/         Prometheus, Loki, OTel Collector, Grafana config
│   └── terraform/              reserved for v2 AWS deployment
├── docs/architecture/        every design-phase doc, in order
├── scripts/                  dev scripts (wait-for-postgres, db seeding)
├── tests/integration/        cross-service / end-to-end tests
└── docker-compose.yml        the entire local stack, one command
```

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

Once running:
- Backend health check: http://localhost:8000/api/v1/health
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
- **Authentication** 🚧 — JWT auth, permission-based RBAC (Phase 3, Section 2) *(current)*
- Microservice Ecosystem — toy service business logic + `/__chaos/inject` fault injection (Phase 1, Section 2.2)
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
