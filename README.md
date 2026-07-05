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

🚧 **Milestone 2 complete: Backend Foundation.** Middleware, structured
error handling, cursor pagination, Alembic, Redis client, and a LangGraph
placeholder are wired up. Still no auth, incidents, agents, or frontend
logic. See [Milestones](#milestones) for what's next.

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
│   └── src/opspilot/
│       ├── api/               versioned route layer (api/v1/...)
│       ├── core/               config, logging
│       ├── db/                 SQLAlchemy engine/session
│       ├── domain/              framework-free entities (Phase 2 schema → Pydantic)
│       ├── services/            business logic, orchestrates repositories
│       ├── repositories/        the only layer that speaks SQLAlchemy
│       └── agents/              LangGraph nodes, state, checkpointing
├── frontend/                 Next.js dashboard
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

## Milestones

This project is built incrementally, one milestone at a time, never as a
single code dump — see the design-phase docs for why. Repository
foundation (this commit) is Milestone 1. Upcoming:

- ~~Milestone 2 — Backend Foundation~~ ✅ (middleware, error handling, pagination, Alembic, Redis, LangGraph placeholder)
- Milestone 3 — Database models & migrations (Phase 2 schema as SQLAlchemy models, first real Alembic revision)
- Milestone 4 — Auth & permission-based RBAC (Phase 3 §2)
- Milestone 5 — Toy microservice business logic + `/__chaos/inject` fault injection (Phase 1 §2.2)
- Milestone 6 — Observability wiring (OTel instrumentation in every service)
- Milestone 7 — LangGraph agents + checkpointing (Phase 4)
- Milestone 8 — Incident API + frontend dashboard
- Milestone 9 — Evaluation harness (Phase 0's accuracy metric, Phase 1 §11)
- Milestone 10 — Terraform (v2, reserved)

## Why these tools

- **uv, not pip/poetry**: single lockfile across a multi-package monorepo (backend + 4 toy services), fast enough that CI and local dev loops don't wait on it.
- **Ruff, not flake8+black+isort**: one tool, one config, does what three used to.
- **Strict mypy**: a project meant to demonstrate production discipline should have a type checker that's actually enforcing something.
- **structlog**: structured logs from day one — required for the `agent_runs`-style observability this whole product is about (see Phase 1 §5.4/§10).
- **Make, not Taskfile**: see the comment at the top of the `Makefile` — revisit if the task graph outgrows it.
