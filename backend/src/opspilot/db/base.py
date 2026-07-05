"""SQLAlchemy declarative base.

Every ORM model (added starting in the database-models milestone) inherits
from this one `Base`. Kept in its own module, separate from the engine/
session setup in `db/session.py`, so Alembic's `env.py` can import
`Base.metadata` without also importing engine-creation code it doesn't need.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
