# Integration & end-to-end tests

Tests here run against the full `docker compose` stack, not against the
backend in isolation. They are the automated version of Phase 1's testing
strategy, Section 11 — in particular the eval harness that asserts an
injected fault produces the correct root-cause hypothesis in the top-2
ranked results.

Empty until the fault-injection and agent-implementation milestones exist
to test against.
