from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session

DATABASE_URL: str = "sqlite:///delivery.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},  # needed for SQLite + Flask
    echo=False,  # set True to log all SQL queries while developing
)


class Base(DeclarativeBase):
    pass


def get_session() -> Session:
    """Return a new SQLAlchemy session. Caller is responsible for closing it."""
    return Session(engine)


def init_db() -> None:
    """Create all tables. Call once on app startup."""
    # Import all models so Base knows about them before create_all
    import models.address   # noqa: F401
    import models.customer  # noqa: F401
    import models.product   # noqa: F401
    import models.order     # noqa: F401
    import models.route     # noqa: F401
    import models.store
    import models.drive_time      # noqa: F401
    import models.drive_time  # noqa: F401

    Base.metadata.create_all(engine)
