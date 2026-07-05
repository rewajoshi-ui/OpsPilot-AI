# OpsPilot AI — Phase 0: Product & System Design

*Status: Draft for review. No architecture or code until this is signed off.*

---

## 1. Product Vision

**Problem:** When production breaks, engineers spend most of their time not fixing the problem but *finding* it — jumping between log dashboards, metrics dashboards, GitHub, deploy history, and old Slack threads, trying to reconstruct "what changed and why did it break." This is slow, stressful, and repeats the same investigative work incident after incident, because nothing learns from the last one.

**Vision:** OpsPilot AI is an assistant that does the *first 15 minutes of incident triage* automatically — the part that's boring, mechanical, and correlational (not the part that requires deep system judgment) — and hands the on-call engineer a ranked hypothesis with evidence, instead of a wall of dashboards.

It is not trying to replace the engineer's judgment. It is trying to replace the *manual correlation grunt work* that happens before judgment can even start.

---

## 2. Target Users

- **Primary:** On-call backend/SRE engineers at small-to-mid-size engineering teams (10–200 engineers) who don't have a dedicated incident-response tooling budget (i.e., not Datadog/PagerDuty-scale companies — they already have this).
- **Secondary:** Engineering managers who want structured postmortems without chasing people to write them.
- **Tertiary:** New/junior engineers doing on-call, who benefit most from a system that surfaces "here's what usually causes this kind of symptom."

---

## 3. User Personas

**1. Priya — Senior Backend Engineer, on-call this week**
Gets paged at 2 AM for elevated 500s. Needs: fastest possible path to "what changed," not a chat interface she has to interrogate. Trusts data, distrusts vague AI summaries. Wants evidence, not conclusions.

**2. Arjun — Engineering Manager**
Doesn't get paged, but owns "why do we have 4 unresolved postmortems from last month." Needs: incidents to *automatically* become structured, searchable knowledge instead of dying in a Slack thread.

**3. Meera — New Grad, first on-call rotation**
Has no institutional memory of past incidents. Needs: "has this happened before, and what fixed it" surfaced to her without having to know who to ask.

---

## 4. Real-World Workflow (v1 target)

1. Alert fires (simulated via synthetic load generator + injected fault, since we have no real production traffic).
2. Incident is created (manually triggered in v1, via a "Report Incident" button or a webhook from a monitoring rule).
3. Multi-agent system pulls: recent logs, recent metric anomalies, recent deploys/commits for the affected service.
4. System proposes a ranked list of probable root causes with supporting evidence (log lines, metric graphs, commit diffs) — not just a paragraph, an evidence trail.
5. Engineer confirms/rejects the hypothesis in the UI (this human feedback loop is important — it's your eval signal and your "Reflection Agent" data).
6. On resolution, a draft postmortem is auto-generated from the incident timeline + confirmed root cause.
7. Incident + resolution is embedded and stored for future "have we seen this before" retrieval.

This loop — **detect → correlate → hypothesize → confirm → document → remember** — is the whole product. Everything else is UI around this loop.

---

## 5. Core Features vs. Nice-to-Have

**Core (the product doesn't exist without these):**
- Incident creation + timeline
- Log ingestion + viewer (can be synthetic/simulated logs, not real CloudWatch)
- Metrics ingestion + viewer
- Multi-agent investigation pipeline (Planner → evidence-gathering agents → Root Cause agent)
- AI-generated root cause hypothesis with cited evidence
- Auto-generated postmortem draft
- Historical incident search (this is what makes it "memory," not just "chatbot")
- Auth + basic RBAC (admin vs engineer — needed to make it look like a real multi-tenant product)

**Nice-to-have (defer without guilt):**
- GitHub Agent / real commit correlation (can simulate with a mock commit feed in v1)
- Deployment Analysis Agent as a *separate* agent (fold into GitHub agent initially)
- Slack notifications (this is an integration, not core value — do it last, it's quick)
- WebSockets/live updates (nice UX, zero architectural risk if deferred)
- Audit logs UI (keep the *data model* for it, skip the UI)
- Full OpenTelemetry tracing (structured logging is enough for v1; add tracing in v2 as a demonstrable skill add-on)
- Reflection Agent as a distinct agent (fold its job into the Root Cause agent's confidence scoring initially)

---

## 6. MVP Scope (What Ships in v1)

- **4 agents, not 9:** Planner, Evidence Agent (merges Log+Metrics+GitHub into one agent with multiple tools — this is a critical simplification, explained below), Root Cause Agent, Report Generation Agent.
- **1 simulated cloud environment:** a log/metrics generator that fakes what CloudWatch would give you, running in Docker, with fault-injection to create realistic incidents on demand.
- **1 real database, properly modeled:** Postgres with the full schema (incidents, services, agent runs, etc.) — this is where you *do* go full production-grade, because it's free and it's where interview questions land hardest.
- **Vector search for historical incidents:** pgvector (free, runs in the same Postgres) instead of OpenSearch/Pinecone.
- **1 free/local LLM path + 1 free-tier hosted API path:** so you can demo with a real frontier model (e.g., a free-tier API) but also show it running fully offline on a self-hosted model (this "portable by design" story is worth more in interviews than raw model quality).
- **Auth + RBAC:** real JWT auth, two roles (admin, engineer). Not SSO/OAuth in v1 — that's a v2 credibility add-on, not core.
- **Deployment:** Docker Compose only in v1. Kubernetes/Terraform-against-real-AWS is a v2/v3 story, written as IaC but not necessarily always running (see Section 7).

---

## 7. Future Roadmap

**v2 (post-MVP, if time allows in the 10–12 weeks or as a "continued development" story):**
- Real GitHub integration (webhook-based, real repo)
- Real Slack integration
- OAuth login
- Terraform module for AWS (RDS, ECS, ALB) written and validated with `terraform plan`, deployed briefly to prove it works, then torn down (keeps cost near-zero, still gives you the real deployment story)
- OpenTelemetry tracing across agents
- WebSocket live incident feed

**v3 (portfolio-continuation / "if I kept building this"):**
- Multi-tenant orgs with real isolation
- Bedrock/self-hosted model routing based on cost/latency tradeoffs
- Canary/automated rollback recommendations (closing the loop from "diagnose" to "remediate")
- Learned incident-similarity ranking (fine-tuned embedding or a learned re-ranker, not just cosine similarity)

---

## 8. Functional Requirements

- Users can authenticate and are scoped to an organization and role.
- Users can view a list of services and their recent incidents.
- Users can trigger or ingest an incident (manual trigger + simulated webhook in v1).
- System ingests logs and metrics tied to a service and time window.
- Multi-agent pipeline runs on incident creation, producing: evidence summary, ranked root cause hypotheses with confidence scores, and citations back to source logs/metrics/commits.
- Users can confirm or reject a hypothesis; this is stored and affects the "Historical Memory" retrieval quality signal.
- System generates a structured postmortem draft on incident resolution, editable by the user.
- Users can search past incidents by symptom/service/keyword, with vector similarity ranking.
- All agent runs are logged with inputs, outputs, latency, and retry count (this is your "observability" story).

## 9. Non-Functional Requirements

- **Portability:** Every component must run via `docker compose up` with zero paid dependencies. Anything AWS-specific must be behind an interface that could be swapped for a real AWS SDK call later (e.g., a `StorageBackend` interface with a local-disk/MinIO implementation now, S3 implementation later).
- **Reliability of the agent pipeline:** each agent call must have retry-with-backoff and a defined failure mode (partial results, not a crash) — this is more impressive than "it works when everything goes right."
- **Observability:** every agent run must be traceable — what tools it called, what it returned, how long it took, whether it retried.
- **Security basics:** hashed passwords, JWT expiry, RBAC enforced at the API layer not just the UI, secrets via `.env` (never committed) — this is the one place where "free" and "correct" fully overlap, so no excuse to skip it.
- **Performance:** not a real target here (no real load), but you should be able to *demonstrate* load-testing methodology (k6/Locust, free) against a couple of endpoints — the skill matters more than the number.

## 10. Success Metrics

Since there are no real users, success metrics are **demonstration metrics** — what you can prove works, not what you can prove is adopted:
- Root cause agent hypothesis matches the injected fault in a documented eval set (e.g., "correct in 8/10 simulated incident scenarios") — this is your equivalent of a product KPI and it is genuinely important to build, not skip.
- P50/P95 latency of the full agent pipeline, measured and graphed.
- Agent retry rate and failure rate under induced tool failures (you should be able to say "I killed the log service mid-investigation and here's what the system did").
- Test coverage on the service layer (a real number, not a vibe).

## 11. Risks and Tradeoffs

- **Risk:** Simulated logs/metrics can feel like a toy. **Mitigation:** make the fault-injection realistic (e.g., actually spike error rates and latency in a real running FastAPI service under load, actually generate log lines from that), so the data is real, only the "cloud" is fake.
- **Risk:** LLM hypothesis quality is genuinely hard to eval. **Mitigation:** build a small labeled eval set of injected-fault → correct-cause pairs early, not as an afterthought.
- **Risk:** Free-tier LLM API rate limits stalling development. **Mitigation:** design the agent layer against an interface, default to a local model (e.g., via Ollama) for dev/testing loops, reserve hosted free-tier calls for demo runs.
- **Tradeoff:** Skipping Kubernetes/real cloud means less "I deployed to AWS" resume bullet weight. Accepted deliberately — a well-reasoned Terraform module you can walk through beats a fragile always-on EC2 box you can't afford to keep running.

## 12. Why Companies Would Actually Use This

Every company with on-call rotations has this pain, and most solve it with tribal knowledge and Slack search, not real tooling — full Datadog/PagerDuty AI incident features are enterprise-priced and often bolted onto existing observability spend. A focused tool that plugs into existing logs/metrics and produces a first-draft investigation is a genuine wedge for teams too small for enterprise incident-AI tooling but tired of manual correlation.

## 13. Similar Products & Differentiation

- **Datadog (Watchdog, Bits AI):** Best-in-class anomaly detection and a strong existing telemetry moat. Differentiation for OpsPilot: single-purpose focus on *root cause narrative + postmortem generation*, not a full observability suite — a companion, not a replacement.
- **PagerDuty (AIOps):** Strong at alert routing/noise reduction. Differentiation: PagerDuty tells you *something* is wrong and who to wake up; OpsPilot's job starts *after* that, doing the investigation.
- **Grafana (+ incident tooling):** Excellent visualization, weaker on automated cross-source correlation and narrative generation.
- **Rootly / incident.io:** Closest real-world analogs — modern incident-management-plus-AI tools. Differentiation for your story: yours is architected multi-agent (explicit planner/evidence/root-cause/report separation) rather than a single LLM call, which is a legitimate technical differentiator you can defend in an interview.

## 14. Features Intentionally Postponed (and Why)

| Feature | Why postponed |
|---|---|
| Real GitHub/Slack integrations | Real value, but they're integration work, not core AI/backend design work — low risk to defer, quick to add later |
| 9-agent structure (GitHub, Deployment, Historical Memory, Reflection as separate agents) | Premature specialization. Better to have 4 agents that are well-designed and evaluated than 9 that are thin | 
| OAuth/SSO | Adds real complexity (provider config, callback flows) for little architectural learning beyond what JWT auth already teaches |
| Kubernetes | Real skill, but Docker Compose already demonstrates containerization competently; k8s adds ops overhead disproportionate to a solo 10-week project |
| Always-on AWS deployment | Conflicts directly with the ₹0 constraint; handled instead as validated-but-not-persistent IaC |
| Full OpenTelemetry distributed tracing | Valuable but secondary to getting structured logging + agent run logging right first |

---

## Challenging Your Assumptions

Here's what I'd tell you if you were on my team and this was your project pitch:

**1. You're still implicitly scoping a platform, not a product.** The original doc has an "Incident Dashboard," "Settings," "Audit Logs," "Search," RBAC, notifications, and nine specialized agents. That's a *system*, and systems take teams months. In 10–12 weeks solo, you have time to build **one investigative loop, done well, end to end** — not a full SaaS surface area. If I had to cut further from even this MVP, I'd cut RBAC down to "role exists in the schema and is checked in one middleware," and I would not build a Settings page at all — just seed config in the DB.

**2. Nine agents is not sophistication, it's surface area you'll have to defend.** In an interview, "why did you need 9 agents" is a question you don't want to be defending with "it seemed thorough." Four well-separated agents with real tool-calling, retries, and structured outputs is *more* impressive than nine thin ones — it shows you understand that agent boundaries should follow real cognitive/data boundaries (gathering evidence vs. reasoning about it vs. writing about it), not just feature-list decomposition.

**3. The "historical memory" feature is the part I'd actually protect most, and it's underspecified in the original doc.** It's what turns this from "an LLM summarizes some logs" (replicable in a weekend) into "a system that gets better/faster at diagnosis over time" (a real differentiator, and the most interesting AI-engineering conversation you'll have in an interview). I'd rather you cut Slack notifications entirely than shortchange this.

**4. Be honest in interviews about what's simulated vs. real** — and this is a strength, not a weakness, if framed right: "I designed the ingestion layer against an interface so the simulated CloudWatch-style log generator today is a drop-in swap for the real AWS SDK later, and I proved the swap works by writing (but not permanently running) the Terraform for it." That sentence alone answers the "is this real" skepticism before it's asked.

**5. What's realistic in 10–12 weeks solo:** the MVP scope in Section 6 — 4 agents, simulated-but-realistic telemetry, real Postgres schema, real auth/RBAC enforcement, pgvector historical search, Docker Compose deployment, one evaluated root-cause accuracy metric, and a Terraform module you can demo applying/destroying. That is genuinely a strong, defensible, *finishable* project. Everything in Section 7 is bonus, attempted only after the MVP is solid — never at its expense.

---

**Open questions for you before we lock this and move to architecture:**
- Are you comfortable with the 4-agent (Planner / Evidence / Root Cause / Report) structure, or is demonstrating a specific agent count/naming from the original brief important to you (e.g., for matching a job description's keywords)?
- Do you want the "simulated cloud" to be a separate service you build (a fake CloudWatch), or should it literally be real Postgres/log-file data from a toy microservice you also build and fault-inject?
