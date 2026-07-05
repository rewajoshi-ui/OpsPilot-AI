"""Repository layer: the only place that speaks SQLAlchemy.

Each repository owns queries for one aggregate (IncidentRepository,
UserRepository, ...). Services depend on repository interfaces, never on
SQLAlchemy sessions directly — this is what makes the service layer
testable without a real database.
"""
