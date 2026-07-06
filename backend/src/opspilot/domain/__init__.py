"""Domain layer: ORM models representing the Phase 2 schema.

See domain/models/ for the actual model classes (Organization, User,
Incident, ...). Models are kept as pure data structures — no business
logic on the classes themselves; that lives in services/. This is a
deliberate, narrower reading of "framework-independent domain layer":
a fully separate Pydantic layer with a mapping step to/from these ORM
models was considered and rejected for now as unnecessary abstraction at
this project's size — repositories return these ORM models directly.
"""
