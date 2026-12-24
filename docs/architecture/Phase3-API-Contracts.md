# OpsPilot AI — Phase 3: API Contracts

*Builds on Phases 0-2. FastAPI, versioned REST, JSON, OpenAPI auto-generated from code.*

---

## 1. Conventions

- Base path: `/api/v1/...` — versioned from day one; a v2 can be added alongside without breaking existing clients, a real production requirement worth demonstrating even solo.
- All responses: `application/json`. Timestamps: ISO 8601 UTC.
- **Pagination**: cursor-based (`?cursor=...&limit=50`), not offset-based — offset pagination degrades badly on large, frequently-inserted tables like `incident_events` and `audit_logs`; cursor pagination is the correct answer and worth defending as such.
- **Filtering**: query params map to indexed columns (`?status=open&severity=sev1`), never arbitrary free-form filter expressions — keeps query patterns predictable and index-able.
- **Error envelope** (consistent shape across all endpoints):
```json
{
  "error": {
    "code": "INCIDENT_NOT_FOUND",
    "message": "Incident 3f2a... does not exist or you do not have access to it.",
    "request_id": "req_8f3e2a1b"
  }
}
```
The `request_id` ties directly to structured logs — when someone reports a bug, you ask for the request ID instead of guessing.

---

## 2. Authorization Design — Built to Evolve Without Rewriting the Service Layer

This is the key decision from Phase 2's follow-up: **no route or service function ever checks `user.role` directly.** Instead:

```python
# v1 implementation
PERMISSIONS_BY_ROLE: dict[str, set[str]] = {
    "admin": {
        "incident:read",
        "incident:write",
        "incident:delete",
        "audit_log:read",
        "org:manage_users",
    },
    "engineer": {"incident:read", "incident:write"},
}


def require_permission(permission: str):
    async def checker(user: User = Depends(get_current_user)):
        if permission not in PERMISSIONS_BY_ROLE[user.role]:
            raise ForbiddenError(permission)
        return user

    return checker


# Route usage — this line never changes when the model evolves:
@router.delete("/incidents/{id}")
async def delete_incident(
    id: UUID, user: User = Depends(require_permission("incident:delete"))
): ...
```

Every route depends on a **permission string**, never a role name. The v1 `PERMISSIONS_BY_ROLE` dict is a hardcoded lookup; the v2 evolution (a real `roles`/`permissions` join-table model, if a genuine business need ever appears) only replaces the *inside* of `require_permission` — swapping the dict lookup for a database query — and every route in the codebase is untouched. This is the exact same "flexible container, typed contents, one swap boundary" pattern used for the evidence bag (Phase 1) and JSONB columns (Phase 2) — worth naming as a consistent architectural signature of the whole system if asked in an interview.

---

## 3. Authentication Endpoints

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/auth/register` | Create org + first admin user |
| POST | `/api/v1/auth/login` | Returns access + refresh token |
| POST | `/api/v1/auth/refresh` | Exchange refresh token for new access token |
| POST | `/api/v1/auth/logout` | Revokes the session (refresh token) |

`POST /auth/login` example:
```json
// Request
{ "email": "priya@acme.com", "password": "..." }

// Response
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "expires_in": 900,
  "user": { "id": "...", "email": "priya@acme.com", "role": "engineer", "org_id": "..." }
}
```

---

## 4. Core Resource Endpoints

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/projects` | `project:read` | List projects in org |
| GET | `/projects/{id}/services` | `service:read` | List services in a project |
| GET | `/incidents` | `incident:read` | List incidents, filterable by `service_id`, `status`, `severity` |
| POST | `/incidents` | `incident:write` | Create an incident — **triggers the LangGraph investigation** |
| GET | `/incidents/{id}` | `incident:read` | Incident detail |
| GET | `/incidents/{id}/events` | `incident:read` | Timeline (paginated) |
| GET | `/incidents/{id}/hypotheses` | `incident:read` | Current ranked root-cause hypotheses with evidence citations |
| POST | `/incidents/{id}/hypotheses/{hyp_id}/confirm` | `incident:write` | Engineer confirms a hypothesis — resumes the graph toward Report generation |
| POST | `/incidents/{id}/hypotheses/{hyp_id}/reject` | `incident:write` | Engineer rejects — resumes the graph back to Planner for more evidence |
| GET | `/incidents/{id}/report` | `incident:read` | Get postmortem draft |
| PATCH | `/incidents/{id}/report` | `incident:write` | Edit postmortem draft |
| GET | `/incidents/search` | `incident:read` | Vector-similarity search: `?q=high+latency+order+service` |
| GET | `/incidents/{id}/agent-runs` | `incident:read` | Observability: every agent invocation for this incident (latency, retries, status) |
| GET | `/audit-logs` | `audit_log:read` | Admin-only |

### `POST /incidents` — the core create-and-investigate flow

```json
// Request
{
  "service_id": "svc_order-service",
  "title": "Elevated 500s on checkout",
  "severity": "sev2",
  "symptom_description": "5xx rate spiked around 14:02 UTC"
}

// Response (202 Accepted — investigation runs async)
{
  "id": "inc_9f2a...",
  "status": "investigating",
  "opened_at": "2026-07-04T14:05:00Z",
  "investigation_run_id": "run_7b1c..."
}
```
Returns `202`, not `200` — the investigation is a background LangGraph run (Phase 1, Section 8's queue-backed worker model), and the client polls `GET /incidents/{id}` or subscribes via the reserved WebSocket channel (Section 6) for status changes, rather than blocking an HTTP request for the duration of a multi-agent investigation.

### `GET /incidents/{id}/hypotheses` — the product's actual payload

```json
{
  "hypotheses": [
    {
      "id": "hyp_1",
      "rank": 1,
      "confidence": 0.82,
      "summary": "Database connection pool exhaustion in Order Service following the 13:58 UTC deploy",
      "evidence": [
        { "type": "log", "log_id": "log_44a...", "excerpt_ref": "log_44a...", "service": "order-service" },
        { "type": "metric", "metric_id": "met_12c...", "metric_name": "db_pool_active", "spike_at": "2026-07-04T13:59:00Z" },
        { "type": "deploy", "commit_sha": "a1b2c3d", "deployed_at": "2026-07-04T13:58:00Z" }
      ]
    }
  ]
}
```
Every hypothesis carries typed evidence references (`log_id`, `metric_id`, `commit_sha`) rather than embedded free text — the frontend resolves these into actual log lines/graphs, and this is what makes the "evidence trail, not just a paragraph" requirement from Phase 0 real rather than a slogan.

---

## 5. Pagination & Filtering Contract (applies uniformly)

```
GET /incidents?status=open&severity=sev1&limit=25&cursor=eyJpZCI6...
```
```json
{
  "items": [ ... ],
  "next_cursor": "eyJpZCI6...",
  "has_more": true
}
```

---

## 6. Real-Time Updates — Interface Reserved, Not Built in v1

Per Phase 0's MVP scope, WebSockets are deferred. The contract is reserved now so adding it later doesn't touch the REST surface: `WS /api/v1/incidents/{id}/live` will emit the same `incident_events` rows as they're inserted (Phase 2), so the frontend's polling fallback (`GET /incidents/{id}/events?since=...`) and the future WebSocket push are two transports over the *same* event schema — not two different data models to keep in sync.

---

## 7. Rate Limiting

Token-bucket per API key / per user, enforced at the FastAPI middleware layer (Redis-backed counter — free, already in the stack from Phase 1). Applies uniformly; no per-endpoint special-casing in v1.

---

## 8. OpenAPI Documentation

FastAPI generates the OpenAPI schema from the route/Pydantic definitions automatically — no hand-maintained spec to drift from the code. Worth stating explicitly in an interview: the contracts in this document are the *source of truth in prose*, but the actual contract enforcement lives in Pydantic models, which is what keeps documentation and implementation from silently diverging.

---

**Before Phase 4 (sequence diagrams for the trickier flows + security deep-dive) — one thing to confirm:**

The hypothesis confirm/reject flow (`POST /incidents/{id}/hypotheses/{hyp_id}/reject`) resumes the LangGraph run from a paused state rather than starting a fresh investigation. Do you want me to design this as a true LangGraph checkpoint/resume (using LangGraph's built-in persistence), or as a simpler "re-invoke the graph with prior evidence pre-loaded" approach? The checkpoint approach is more architecturally correct and a stronger interview story; the re-invoke approach is simpler to implement and debug.
