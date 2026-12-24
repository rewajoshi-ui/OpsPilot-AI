# Original backend incident milestone

The original backend now shares its LangGraph investigation code with the standalone lab. The authenticated incident API uses the existing Postgres Incident, IncidentEvent and Report models, and the lightweight integrated browser console is served by the original FastAPI app at `/incident-console`. The original Next.js skeleton is preserved; it is not this console.

## Run it

With your own local configuration, Postgres/pgvector running and schema migrated:

```bash
cd backend
uv run python -m opspilot.bootstrap --org "Demo Company" --email admin@example.com --demo
uv run uvicorn opspilot.main:app --host 127.0.0.1 --port 8000
```

The bootstrap asks you for a password; it creates one fictional tenant, administrator, Toy Commerce project, and the synthetic service registry. Keep this development app on loopback.

Open http://127.0.0.1:8000/incident-console, sign in, select Toy Commerce and order-service, give the incident a title, then create it. Select User dependency failure. Inspect the HTTP evidence and ranked cause. Confirm or reject, with a note. Export the report JSON. You can copy the incident UUID, sign out, sign back in and reload the persisted incident.

## Contract

- POST /api/v1/incidents creates an incident belonging to a registered service in the current user's organization.
- GET /api/v1/incidents/{id} retrieves its timeline and draft report.
- POST /api/v1/incidents/{id}/investigate takes one labelled synthetic scenario; the graph either pauses at human review or records an inconclusive draft.
- POST /api/v1/incidents/{id}/review takes a proposed hypothesis ID, confirm/reject decision and optional note. The backend locks the incident row, verifies the candidate, resumes the actual saved LangGraph checkpoint when CHECKPOINT_BACKEND=postgres, or reconstructs the deterministic pause from immutable observations in memory mode. It compares the hypotheses to the persisted proposal and commits the review and draft report atomically. Graph checkpoints use their own DB transaction; a matching review can recover a completed graph if the report transaction failed.
- Confirmation of a likely cause does not mark the underlying operational incident resolved. It remains investigating.
- Incidents are one investigation/review attempt in this milestone. No automatic remediation or production telemetry.

## What has been verified

Actual PostgreSQL with pgvector: all 79 backend tests passed, including lifecycle tests in memory and PostgreSQL modes with direct SQL verification of persisted checkpoint rows, including new integration test for authenticated lifecycle, denied cross-tenant creation/access/review, denied invalid or duplicate review, stored evidence, fresh app reload, persisted draft report. Both inline browser scripts passed Node syntax checks. All eight standalone lab tests also passed including four real HTTP fault scenarios. [GitHub Actions verified both browser smoke tests](https://github.com/rewajoshi-ui/OpsPilot-AI/actions/runs/51556566115), including login, incident creation, pause, fresh page reload, review, report export, logout and the mobile width assertion. The original mobile test failed, revealing a responsive overflow bug; the corrected layout passed the rerun. All 39 toy-service tests passed locally. Ruff lint and format passed for all 140 Python sources; strict mypy passed for backend and all four toy-service source trees. Local Chromium download was denied (HTTP 403), so browser evidence comes from GitHub Actions.

## Not yet implemented

Set CHECKPOINT_BACKEND=postgres before running the original backend to use LangGraph's real AsyncPostgresSaver. Startup initializes checkpoint tables; a fresh app resumes the saved checkpoint. The memory option uses deterministic replay instead. Checkpoint retention/orphan cleanup and production scaling are not implemented. Production audit/rate limits/password resets/MFA, distributed observability adapters (Loki/Prometheus/OTel/deploys), vector history search, asynchronous long-running jobs, retry/cancel/reopen lifecycle, general LLM-based incident reasoning, and the full Next.js dashboard remain separate platform work. The integrated API currently uses explicit synthetic fixtures; the real local HTTP fault harness is available in the standalone lab. No paid services required.
