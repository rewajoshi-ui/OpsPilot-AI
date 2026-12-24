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
- POST /api/v1/incidents/{id}/investigate takes one labelled synthetic scenario or opt-in `live` mode; the graph either pauses at human review or records an inconclusive draft.
- POST /api/v1/incidents/{id}/review takes a proposed hypothesis ID, confirm/reject decision and optional note. The backend locks the incident row, verifies the candidate, resumes the actual saved LangGraph checkpoint when CHECKPOINT_BACKEND=postgres, or reconstructs the deterministic pause from immutable observations in memory mode. It compares the hypotheses to the persisted proposal and commits the review and draft report atomically. Graph checkpoints use their own DB transaction; a matching review can recover a completed graph if the report transaction failed.
- Confirmation of a likely cause does not mark the underlying operational incident resolved. It remains investigating.
- Incidents are one investigation/review attempt in this milestone. No automatic remediation or production telemetry.

## Optional live local experiment

Set `ENVIRONMENT=local` and `CHAOS_MODE=true`, run the toy services locally or via the original Compose configuration, and sign in as the local admin. The console will offer Live local toy service probes. The backend verifies fixed local toy health identities and probes synthetic user lookup, order creation and fake notification endpoints; it never injects a fault itself. To see a real dependency failure, use the standalone lab or the existing toy-service chaos endpoint in the isolated local stack. The real backend integration test ran three separate local FastAPI services, injected user-service HTTP 500, then observed user 500 → checkout 502, notification 202. The evidence and reviewed report were stored in PostgreSQL. Only local administrators can initiate the live probes; external hosts, redirects and credentials in origin URLs are rejected.

## Historical similarity

Confirming a hypothesis stores a local 1536-dimensional hashed-token vector in the existing pgvector Embedding table. `GET /api/v1/incidents/history/search?q=checkout%20dependency` orders by exact cosine similarity and filters to the authenticated organization and active registry records. The console's history search loads the matched incident. This is lexical token hashing (possible collisions, no semantic meaning or LLM claims), not semantic/RAG retrieval. Only newly confirmed incidents are indexed; rejects and unresolved probes are not. Local tests confirmed matching and cross-tenant exclusion.

## What has been verified

All 81 original backend tests passed on real PostgreSQL with pgvector, including login, tenant scoping, memory and durable LangGraph checkpoint restarts, persisted evidence, review and reports. Both lifecycle variants now also verify tenant-isolated vector search; the new real local HTTP integration test captures and persists user 500 → checkout 502, notification 202, and confirms the proposed cause. The separate standalone lab passed eight tests including four real HTTP scenarios. The four toy services passed 39 tests.

[GitHub Actions verified both browser smoke tests](https://github.com/rewajoshi-ui/OpsPilot-AI/actions/runs/51556566115), including the corrected narrow mobile layout. The new history-search browser assertion is pending a fresh CI run. Local Chromium download was denied (HTTP 403); browser proof comes from GitHub Actions.

## Not yet implemented

Set CHECKPOINT_BACKEND=postgres before running the original backend to use LangGraph's real AsyncPostgresSaver. Startup initializes checkpoint tables; a fresh app resumes the saved checkpoint. The memory option uses deterministic replay instead. Checkpoint retention/orphan cleanup and production scaling are not implemented. Production audit/rate limits/password resets/MFA, distributed observability adapters (Loki/Prometheus/OTel/deploys), semantic history search, asynchronous long-running jobs, retry/cancel/reopen lifecycle, general LLM-based incident reasoning, and the full Next.js dashboard remain separate platform work. The integrated API supports labelled fixtures and optional local HTTP business probes. Historical search uses deterministic hashed-token vectors, not learned semantic embeddings. No Loki/Prometheus/OTel/deploy adapters are claimed. No paid services required.
