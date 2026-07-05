"""Service layer: application/business logic.

Services orchestrate repositories + domain models to fulfill a use case
(e.g. "create an incident and start an investigation"). Route handlers in
api/ stay thin and delegate here — this is the layer unit tests target.
"""
