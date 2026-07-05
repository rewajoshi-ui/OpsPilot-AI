"""Seed the local database with baseline demo data.

Intentionally a stub in the repository-foundation milestone: the ORM
models and repositories this script would use (Phase 2's schema) don't
exist as code yet. Wired into `make seed` now so the command is
discoverable from day one, even though it errors clearly until a later
milestone implements it.
"""


def main() -> None:
    raise NotImplementedError(
        "Seeding depends on the ORM models milestone (Phase 2 schema as "
        "SQLAlchemy models), not yet implemented. See docs/architecture/"
        "Phase2 for the target schema."
    )


if __name__ == "__main__":
    main()
