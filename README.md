# OpsPilot AI

**Evidence-backed incident response lab for a local microservice ecosystem.**

OpsPilot investigates incidents using actual local HTTP probe responses or clearly labelled synthetic scenarios, proposes evidence-linked root-cause hypotheses, pauses for human review, and persists a draft postmortem. The original FastAPI backend provides tenant-scoped authentication, PostgreSQL incident records, real LangGraph checkpointing, and local pgvector similarity search.

The current implementation is a tested local portfolio MVP, not a production autonomous incident-response system. The ranking rules and historical vectors are deterministic; no LLM, paid API, production telemetry, or automatic remediation is required.

**Cost constraint: ₹0.** All runnable components use local open-source tooling.

## What works

- Four independently runnable FastAPI toy services: user, checkout/order, notification, and recommendation. Checkout calls the user and notification services over real HTTP.
- Safe local fault injection with a finite duration; evidence capture records status, elapsed time and individual request IDs. Real HTTP failure propagation is demonstrated, not fabricated.
- LangGraph workflow: plan → collect evidence → rank supported causes → human interrupt/review → draft report. Hypothesis scores are rules, not calibrated probabilities.
- Original authenticated incident API: session-backed login, single-use refresh rotation, logout, current database role checks, tenant-scoped admin/engineer access, incident timeline and report persistence.
- Real PostgreSQL LangGraph checkpoints (opt in with `CHECKPOINT_BACKEND=postgres`); deterministic replay of immutable evidence in memory mode.
- An authenticated browser incident console with persisted workflow, history search and JSON export, plus a simpler no-database standalone lab.
- Local pgvector search of confirmed incidents using deterministic 1536-dimensional hashed-token vectors. This is lexical similarity, not semantic embedding/RAG.

## Quickstart: standalone lab (fastest, no Docker)

Requires Python 3.12. From the repository root:

```bash
python -m pip install -r demo/requirements.txt
python -m uvicorn demo.app:app --host 127.0.0.1 --port 8080
```

Open http://127.0.0.1:8080. Select a labelled scenario, investigate, review the evidence, confirm or reject a proposed hypothesis, then export the draft report. Keep the lab on loopback; this standalone version has no authentication.

To launch actual isolated toy-service processes and observe a user-service fault, run:

```bash
python -m demo.live_lab --scenario user-outage --review
```

The lab starts three toy services on temporary loopback ports, injects a short-lived HTTP 500 into user-service, captures real HTTP outcomes, and stops those child processes. See [standalone lab documentation](demo/README.md).

## Quickstart: authenticated PostgreSQL console

Requires Python 3.12, Docker Compose (for local Postgres/pgvector and Redis), and [uv](https://docs.astral.sh/uv/). No Node or Next.js is required for this console.

1. From the repository root, copy `.env.example` to `.env`; choose a random JWT secret and a local Postgres password. The file is for your own machine; do not commit it.
2. Start the local data services and install dependencies:

   ```bash
   docker compose up -d postgres redis
   uv sync --all-packages --group dev
   ```

3. For a backend running directly on your PC, set the values in your terminal using your local DB password and chosen JWT secret (URL-encode special characters in the database connection URL). In Windows Anaconda Prompt:

   ```bat
   set DATABASE_URL=postgresql+asyncpg://opspilot:YOUR_LOCAL_PASSWORD@127.0.0.1:5432/opspilot
   set JWT_SECRET_KEY=YOUR_CHOSEN_RANDOM_SECRET
   set REDIS_URL=redis://127.0.0.1:6379/0
   set ENVIRONMENT=local
   set CHECKPOINT_BACKEND=postgres
   set CHAOS_MODE=false
   cd backend
   uv run alembic upgrade head
   uv run python -m opspilot.bootstrap --org "Demo Company" --email admin@example.com --demo
   uv run uvicorn opspilot.main:app --host 127.0.0.1 --port 8000
   ```

   On macOS/Linux, use `export` rather than `set` for the environment assignments. The bootstrap asks for a new local administrator password; it creates a fictional organization, project and services.

4. Open http://127.0.0.1:8000/incident-console and sign in. Choose Toy Commerce and order-service, create a titled incident, investigate the user dependency failure fixture, review and export. Copy the incident UUID to reload after sign-out or restart. Use history search after confirming an incident.

See [integrated walkthrough and live-probe safety](docs/INCIDENT-MILESTONE.md) and [auth milestone](docs/AUTH-MILESTONE.md). The original backend also supports admin-only local probes with explicit configuration (`ENVIRONMENT=local`, `CHAOS_MODE=true`, known toy origins). Never use the development stack to process real customer data.

## Verification

| Real local experiment | User lookup | Checkout | Notification | Ranked cause |
| --- | --- | --- | --- | --- |
| User dependency fault | 500 | 502 | 202 | User-service dependency |
| Direct checkout fault | 200 | 500 | 202 | Checkout service |
| Notification fault | 200 | 201 | 500 | Notification degradation |
| Healthy probes | 200 | 201 | 202 | No supported failure hypothesis |

The notification-only case matters: the order succeeds even though a best-effort notification fails. The engine must distinguish partial degradation from a service outage.

- **81 backend tests passed** using real isolated PostgreSQL + pgvector, including session security, tenant isolation, durable checkpoint restart, incident/report persistence, historical search, and original API capture of a real local injected failure.
- **39 toy-service tests passed; 8 standalone lab tests passed.** The standalone integration test exercises all four real HTTP scenarios above.
- **Both browser smoke tests passed:** [GitHub Actions evidence](https://github.com/rewajoshi-ui/OpsPilot-AI/actions/runs/51558649175), including authenticated login, creation, review, reload, export, history search, logout and corrected mobile layout.
- **Original [CI](https://github.com/rewajoshi-ui/OpsPilot-AI/actions/runs/51558649211) passed** lint/format, strict mypy, backend + toy tests and Docker builds for the backend and all four toy services. The Alembic migration and demo organization bootstrap also passed locally on fresh PostgreSQL. See [current Actions runs](https://github.com/rewajoshi-ui/OpsPilot-AI/actions) for later changes.

These are functional and integration checks, not claims of production accuracy or performance improvement.

## Architecture

```
Local toy HTTP services or labelled fixtures
              |
         Evidence records
              |
   LangGraph planner / evidence / rank
              |
         Human review
              |
       Draft report + timeline
              |
  PostgreSQL / pgvector history search
```

| Component | Implemented in local MVP |
| --- | --- |
| Toy service ecosystem | Four FastAPI services and fault injection |
| Backend | FastAPI, SQLAlchemy, PostgreSQL, JWT sessions and tenant-scoped RBAC |
| Workflow | Deterministic LangGraph nodes, human interrupt/resume, actual Postgres saver |
| History | Tenant-scoped exact cosine retrieval using hashed-token vectors |
| UI | Authenticated FastAPI-served incident console plus standalone lab |
| Planned platform | Prometheus/Loki/OpenTelemetry ingestion, deployment correlation, semantic/LLM components, full Next.js dashboard |

## Repository layout

```
backend/                   Original FastAPI application + migrations
  src/opspilot/agents/     Working investigation graph, probes, checkpoints, token vectors
  src/opspilot/api/        Authenticated management and incident routes
  src/opspilot/repositories/   Persistence and tenant-scoped queries
  src/opspilot/static/     Authenticated browser console
  tests/                   Backend integration and browser tests
demo/                      Standalone lab, real local fault harness and browser tests
toy-services/              Four independent toy service implementations
frontend/                  Original Next.js scaffold (not the implemented console)
infra/observability/       Original planned observability stack configuration
docs/architecture/         Original Phase 0–4 design history
docs/                      Implemented milestone walkthroughs and verification
```

## Original architecture and roadmap

The original design documents are preserved as the target architecture, not a statement that every proposed capability is implemented.

1. [Phase 0 — Product & System Design](docs/architecture/Phase0-Product-Design.md)
2. [Phase 1 — System Architecture](docs/architecture/Phase1-System-Architecture.md)
3. [Phase 2 — Database Schema](docs/architecture/Phase2-Database-Schema.md)
4. [Phase 3 — API Contracts](docs/architecture/Phase3-API-Contracts.md)
5. [Phase 4 — LangGraph Checkpointing](docs/architecture/Phase4-Checkpointing.md)

Still planned: live distributed logs, metrics, traces and deployment correlation; learned semantic retrieval and general LLM reasoning; asynchronous workers, retry/reopen and cleanup policies; full Next.js dashboard; production audit, rate limiting, password recovery, MFA and hardened cloud deployment. The local console and fake toy services are for controlled experiments only.
