# OpsPilot AI — Phase 2: Database Schema Design

*Builds on Phase 0 (product) and Phase 1 (architecture). Target: PostgreSQL + pgvector, ₹0 cost.*

---

## 1. Design Principles

1. **Postgres does everything** — relational data, JSONB for semi-structured payloads, and vectors via `pgvector`. No separate vector DB, no separate document store. This is a deliberate simplification defensible at this project's scale (Phase 1, Section 8 names the upgrade path if it's ever outgrown).
2. **Tables store decisions and evidence, not raw telemetry.** The full firehose of logs/metrics/traces lives in the observability stack (Loki/Prometheus). Postgres stores what an incident's investigation actually *used and cited* — a small, meaningful, queryable subset — plus all the product-layer entities (users, orgs, incidents, reports).
3. **Every table that can be multi-tenant is multi-tenant from day one** (`org_id` present and indexed), even though v1 might only ever have one organization in practice. Retrofitting tenant isolation later is painful; building it in now costs nothing.
4. **UUID primary keys** everywhere — avoids sequential-ID enumeration issues and makes eventual multi-region/replicated setups trivial, both real production concerns worth having an opinion on in an interview.

---

## 2. Core Tables

### `organizations`
Root of the multi-tenancy tree. `id`, `name`, `created_at`.

### `users`
`id`, `org_id (FK)`, `email (unique per org)`, `hashed_password`, `role (enum: admin, engineer)`, `created_at`. Role is intentionally a simple enum, not a separate `roles`/`permissions` join table — full RBAC-as-data (many roles, many permissions, many resources) is over-engineering for two roles; the schema can grow into a join table later if a third role ever needs to exist.

### `sessions`
`id`, `user_id (FK)`, `refresh_token_hash`, `expires_at`, `created_at`, `revoked_at (nullable)`. Storing only the *hash* of the refresh token (never the raw token) is the same principle as password storage — if this table leaks, no one can forge sessions from it.

### `api_keys`
`id`, `org_id (FK)`, `key_hash`, `name`, `created_at`, `revoked_at (nullable)`. Same hash-only principle. Exists for future machine-to-machine access (e.g., a real Slack/GitHub webhook authenticating back to OpsPilot).

### `projects` → `services`
`projects`: `id`, `org_id (FK)`, `name`. `services`: `id`, `project_id (FK)`, `name`, `description`. This two-level grouping (org → project → service) matches how real companies organize infrastructure (a project/team owns several services) and gives you a believable multi-service story without needing a real company's org chart.

### `incidents`
`id`, `service_id (FK)`, `reported_by (FK → users, nullable — system-triggered incidents have no human reporter)`, `title`, `status (enum: open, investigating, resolved, closed)`, `severity (enum: sev1–sev4)`, `opened_at`, `resolved_at (nullable)`.

### `incident_events`
`id`, `incident_id (FK)`, `event_type (enum: status_change, agent_started, hypothesis_proposed, hypothesis_confirmed, comment, deploy_detected, ...)`, `payload (JSONB)`, `created_at`. This is the timeline — deliberately event-sourced (append-only) rather than mutating incident fields directly, so the full history of an incident's investigation is reconstructible and auditable. JSONB payload keeps this table schema-stable even as new event types are added (a direct analog to the evidence-bag philosophy from Phase 1).

### `agent_runs`
`id`, `incident_id (FK)`, `agent_name`, `input (JSONB)`, `output (JSONB)`, `status (enum: success, failed, partial)`, `retry_count`, `latency_ms`, `created_at`. This is the AI-observability table from Phase 1 Section 5.4 — every agent invocation, queryable for the eval metrics from Phase 0 (accuracy, latency, retry rate).

### `embeddings`
`id`, `incident_id (FK)`, `embedding (vector(1536))`, `source_text`, `created_at`. One row per incident (or per key evidence chunk, if you later want finer-grained retrieval) — this backs the Historical Memory search from Phase 0. Indexed with `ivfflat` or `hnsw` for approximate nearest-neighbor search.

### `agent_memory`
`id`, `org_id (FK)`, `key`, `value (JSONB)`, `embedding (vector, nullable)`, `created_at`. Distinct from `embeddings`: this is generalized "learned pattern" storage for a future Reflection Agent — e.g., "auth failures in Order Service are usually caused by a token-expiry misconfig, confirmed 4/5 times" — cross-incident learned associations, not a single incident's record.

### `reports`
`id`, `incident_id (FK, unique — one report per incident)`, `content (text/markdown)`, `status (enum: draft, published)`, `created_at`, `updated_at`.

### `logs`, `metrics` (evidence-citation tables, not firehose — see callout above)
`logs`: `id`, `incident_id (FK)`, `service_id (FK)`, `ts`, `level`, `message`. `metrics`: `id`, `incident_id (FK)`, `service_id (FK)`, `metric_name`, `ts`, `value`. Populated by the Evidence Agent when it cites specific evidence in a hypothesis — this is what lets the frontend show "here's the exact log line and metric spike the AI is pointing at" without querying Loki/Prometheus again at read time.

### `notifications`
`id`, `org_id (FK)`, `user_id (FK, nullable — broadcast notifications)`, `channel (enum: slack, email)`, `payload (JSONB)`, `status (enum: pending, sent, failed)`, `sent_at`.

### `audit_logs`
`id`, `org_id (FK)`, `user_id (FK)`, `action`, `resource_type`, `resource_id`, `metadata (JSONB)`, `created_at`. Append-only, never updated or deleted by the application layer (only by a retention job, if ever) — this is the property that actually makes an audit log meaningful.

---

## 3. Key Design Decisions & Tradeoffs

**JSONB vs. normalized columns for `payload`/`output`/`metadata`:** Chosen deliberately for tables whose shape needs to evolve without migrations — agent outputs, incident events, audit metadata. The tradeoff: you lose query-time type safety and easy `WHERE` filtering on nested fields (mitigated with GIN indexes on JSONB columns where you do need to filter, e.g., `agent_runs.output->>'confidence'`). This is the same "flexibility over strict typing at the container level, strong typing inside" philosophy from Phase 1's evidence-bag decision, applied consistently to the database — worth naming explicitly as a repeated architectural theme if asked about it.

**Why `incident_events` instead of just updating `incidents.status`:** An event-sourced timeline is the only way to answer "what happened, in what order, and why" after the fact — which is literally the product's core value proposition (Phase 0, Section 4). Mutating `incidents` in place would destroy exactly the history the postmortem generator needs.

**Why one `embeddings` row per incident, not per log line:** Embedding every log line would be expensive and mostly noise — the useful retrieval unit is "has an incident like this happened before," not "has this log line appeared before." Coarser embedding granularity is a conscious choice; a documented v2 option is embedding key evidence *chunks* (not every line) if incident-level retrieval proves too coarse.

**Indexing strategy:**
- B-tree indexes on every foreign key (`org_id`, `service_id`, `incident_id`, etc.) — the multi-tenant filter is on nearly every query, so this is not optional.
- GIN index on JSONB columns queried by key (`agent_runs.output`, `audit_logs.metadata`).
- `ivfflat`/`hnsw` index on `embeddings.embedding` and `agent_memory.embedding` for vector similarity search.
- Composite index on `incidents (service_id, status, opened_at)` — the dashboard's primary query pattern ("open incidents for this service, most recent first").

**Partitioning (named, not necessarily built):** `agent_runs`, `audit_logs`, and `incident_events` are natural candidates for time-based partitioning once they grow large (they're append-heavy, time-ordered, and old partitions are rarely queried). Worth mentioning as a scaling answer even if you don't implement it for a project at this scale.

**Soft-delete vs. hard-delete:** Product entities (`incidents`, `services`, `projects`) get a `deleted_at` nullable column (soft delete) — accidentally hard-deleting an incident should not be possible from the API. `audit_logs` and `incident_events` are never deleted at all by the application.

---

## 4. Where This Connects Back to Phase 1

- `services` is the join point between the toy microservice ecosystem (Phase 1, Section 2) and the product data model — each toy service registers as a row here.
- `agent_runs` is the concrete implementation of the "AI observability" requirement from Phase 1, Section 5.4.
- `embeddings` + `agent_memory` are the concrete implementation of the Historical Memory capability that Phase 0 flagged as the feature worth protecting most.
- The `logs`/`metrics` tables are the concrete implementation of the `TelemetryBackend` interface's *write side* — when the Evidence Agent calls `get_logs()` against Loki, whatever it decides to cite gets persisted here for the UI and the postmortem.

---

**Before Phase 3 (API contracts) — one thing I want your call on:**

Do you want `role` (admin/engineer) to stay a simple two-value enum as designed, or do you want me to build out a proper `roles`/`permissions` join-table model now, even though only two roles exist today? The tradeoff: the join-table version is more impressive to point at in a "design a permission system" interview question, but it's real complexity you'd be maintaining for a distinction (admin vs. engineer) that doesn't need it yet.
