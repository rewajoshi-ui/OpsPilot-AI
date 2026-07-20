# OpsPilot AI

> An AI-powered incident response platform that automates the first stage of production incident investigation.

OpsPilot AI is a production-inspired platform built to explore how modern AI agents can assist engineers during service outages. It combines distributed systems, observability, backend engineering, and agentic AI into a single platform capable of collecting evidence, investigating failures, and generating structured incident reports.

The project is intentionally built in incremental phases, with each milestone producing a runnable, testable system before introducing additional complexity.

---

## Current Status

Current phase: **Authentication**

Completed:

- Foundation
- Data Layer
- Platform Services
- Authentication

In Progress:

- Toy Microservice Ecosystem
- Distributed Observability
- Agent Intelligence
- Frontend Dashboard
- Cloud Deployment

Current test status:

```
24 Passed
51 Skipped
0 Failed
```

---

## Features

Current capabilities include:

- JWT Authentication
- Refresh Token Support
- Organization Management
- User Management
- Project Management
- Service Registry
- Repository Pattern
- Service Layer Architecture
- SQLAlchemy ORM
- Alembic Database Migrations
- Cursor Pagination
- Structured Error Handling
- Dependency Injection
- Docker Compose Development Environment
- LangGraph Integration Scaffold

---

## Architecture

```
                          Next.js Dashboard
                                 │
                                 │
                         FastAPI Backend API
                                 │
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
 Service Layer          Repository Layer          Agent Layer
        │                        │                        │
        └────────────────────────┼────────────────────────┘
                                 │
                         PostgreSQL + pgvector
                                 │
                    Redis • OpenTelemetry • Loki
```

The backend follows a layered architecture where API routes remain thin, business logic lives inside services, persistence is isolated within repositories, and infrastructure concerns remain independent from application logic.

---

## Repository Structure

```
opspilot-ai/

├── backend/
│   ├── alembic/
│   └── src/opspilot/
│       ├── api/
│       ├── core/
│       ├── db/
│       ├── domain/
│       ├── repositories/
│       ├── schemas/
│       ├── services/
│       └── agents/
│
├── frontend/
│
├── toy-services/
│   ├── user-service/
│   ├── order-service/
│   ├── notification-service/
│   └── recommendation-service/
│
├── infra/
│   ├── observability/
│   └── terraform/
│
├── docs/
│
├── scripts/
│
├── tests/
│
└── docker-compose.yml
```

---

## Tech Stack

| Category | Technologies |
|-----------|--------------|
| Backend | FastAPI, Python 3.13 |
| Database | PostgreSQL, SQLAlchemy, Alembic |
| Vector Storage | pgvector |
| AI Framework | LangGraph |
| Authentication | JWT |
| Caching | Redis |
| Observability | Prometheus, Grafana, Loki, OpenTelemetry |
| Frontend | Next.js |
| Development | Docker Compose, uv |
| Quality | Ruff, mypy, pytest |

---

## Getting Started

### Prerequisites

- Docker
- Docker Compose
- Python 3.13+
- Node.js 20+
- uv

Clone the repository.

```bash
git clone https://github.com/<your-username>/opspilot-ai.git

cd opspilot-ai
```

Create the environment file.

```bash
cp .env.example .env
```

Install dependencies.

```bash
make install
```

Start the complete development environment.

```bash
make up
```

Available services:

| Service | URL |
|---------|-----|
| Backend API | http://localhost:8000 |
| API Documentation | http://localhost:8000/docs |
| Frontend | http://localhost:3001 |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |

---

## Development

Useful commands:

```bash
make lint

make format

make typecheck

make test

make migrate

make migrate-history

make migrate-down
```

Run

```bash
make help
```

to view the complete list of available commands.

---

## Development Roadmap

| Phase | Status |
|--------|--------|
| Foundation | Complete |
| Data Layer | Complete |
| Platform Services | Complete |
| Authentication | Complete |
| Toy Microservice Ecosystem | In Progress |
| Observability | Planned |
| Agent Intelligence | Planned |
| Frontend Dashboard | Planned |
| Cloud Deployment | Planned |

---

## Design Principles

OpsPilot AI is built using production engineering practices rather than as a collection of isolated features.

The project emphasizes:

- Layered architecture
- Separation of concerns
- Strong typing
- Dependency injection
- Repository pattern
- Incremental database migrations
- Structured logging
- Automated testing
- Reproducible local development
- Modular AI agent orchestration

Each development phase produces a working system that is independently testable before introducing the next layer of functionality.

---

## Architecture Documentation

Every major design decision is documented before implementation.

Available design documents:

- Phase 0 — Product Design
- Phase 1 — System Architecture
- Phase 2 — Database Schema
- Phase 3 — API Contracts
- Phase 4 — LangGraph Checkpointing

These documents describe the reasoning, trade-offs, and implementation approach behind each stage of the project.

---

## Project Vision

The long-term objective of OpsPilot AI is to build an AI-assisted incident response platform capable of:

- Monitoring distributed services
- Collecting logs, traces, and metrics
- Coordinating multiple investigation agents
- Identifying probable root causes
- Generating structured incident reports
- Assisting engineers throughout the incident lifecycle

The project is intended as an exploration of agentic workflows applied to real-world backend and cloud engineering problems.

---

## License

MIT License