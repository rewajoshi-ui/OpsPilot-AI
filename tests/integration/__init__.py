"""Cross-service integration tests.

Distinct from backend/tests/ (which unit/integration-tests the backend in
isolation): these tests exercise the full docker-compose stack — e.g.
"inject a fault into order-service, create an incident, assert the
investigation pipeline cites the right evidence." Populated starting with
the fault-injection + agent-implementation milestones; empty for now.
"""
