from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session

# ---------------------------------------------------------------------------
# Database URL
# ---------------------------------------------------------------------------
# Set DATABASE_URL in .env to switch between SQLite and PostgreSQL:
#
#   SQLite (development):
#     DATABASE_URL=sqlite:///delivery.db
#
#   PostgreSQL (production):
#     DATABASE_URL=postgresql://user:password@localhost/routerunner
#
# If not set, defaults to SQLite.
# ---------------------------------------------------------------------------

DATABASE_URL: str = os.environ.get("DATABASE_URL", "sqlite:///delivery.db")

# SQLite needs check_same_thread=False for Flask's threaded requests.
# PostgreSQL doesn't need this (and doesn't accept it).
# Force UTC session timezone on PostgreSQL so TIMESTAMP WITHOUT TIME ZONE columns
# store and return raw UTC values — prevents the server's OS/pg timezone from
# silently converting datetimes on the way in/out.
_connect_args = (
    {"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {"options": "-c timezone=UTC"}
)

engine = create_engine(
    DATABASE_URL,
    connect_args=_connect_args,
    echo=False,  # set True to log all SQL queries while developing
    pool_pre_ping=True,  # verify connections before use (important for PostgreSQL)
)


class Base(DeclarativeBase):
    pass


def get_session() -> Session:
    """Return a new SQLAlchemy session. Caller is responsible for closing it."""
    return Session(engine)


def init_db() -> None:
    """Create all tables. Call once on app startup."""
    import models.address    # noqa: F401
    import models.customer   # noqa: F401
    import models.product    # noqa: F401
    import models.order      # noqa: F401
    import models.route      # noqa: F401
    import models.store      # noqa: F401
    import models.drive_time # noqa: F401
    import models.user       # noqa: F401  ← new

    Base.metadata.create_all(engine)
