"""
reset_db.py — Drop all tables and reinitialise with a clean schema.

Creates:
  - Store 420 (Dunfermline)
  - Default admin user (from .env DEFAULT_USERNAME / DEFAULT_PASSWORD)

Usage:
    python reset_db.py
    python reset_db.py --yes   # skip confirmation prompt
"""

from __future__ import annotations

import sys
from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import text

from database import engine, init_db, get_session, Base
from models.address import Address
from models.store import Store
from models.user import User


def reset(skip_confirm: bool = False) -> None:
    db_url = str(engine.url)
    display_url = db_url.split("@")[-1] if "@" in db_url else db_url  # hide password

    print()
    print("=" * 52)
    print("  RouteRunner — Database Reset")
    print("=" * 52)
    print(f"  Target: {display_url}")
    print()
    print("  This will DROP all tables and recreate them.")
    print("  All existing data will be permanently deleted.")
    print()

    if not skip_confirm:
        confirm = input("  Type 'yes' to continue: ").strip().lower()
        if confirm != "yes":
            print("  Cancelled.")
            return

    # ── Drop all tables ───────────────────────────────────────────────────
    print()
    print("  Dropping all tables...")

    # Import all models so Base knows about them
    import models.address    # noqa: F401
    import models.customer   # noqa: F401
    import models.product    # noqa: F401
    import models.order      # noqa: F401
    import models.route      # noqa: F401
    import models.store      # noqa: F401
    import models.drive_time # noqa: F401
    import models.user       # noqa: F401

    with engine.begin() as conn:
        # Disable FK checks during drop (PostgreSQL needs CASCADE)
        Base.metadata.drop_all(bind=conn)

    print("  Tables dropped.")

    # ── Recreate schema ───────────────────────────────────────────────────
    print("  Creating fresh schema...")
    init_db()
    print("  Schema created.")

    # ── Seed store ────────────────────────────────────────────────────────
    print("  Seeding store...")
    session = get_session()

    store_address = Address(
        premise  = "18",
        street   = "Halbeath Road",
        postcode = "KY12 7QY",
        park_lat = 56.0754,
        park_lng = -3.4439,
        door_lat = 56.0754,
        door_lng = -3.4439,
        average_time_parked_per_crate = 60,
        notes    = "",
    )
    session.add(store_address)
    session.flush()

    store = Store(id=420, name="Dunfermline", address_id=store_address.id)
    session.add(store)

    # ── Default admin user ────────────────────────────────────────────────
    import os
    username = os.environ.get("DEFAULT_USERNAME", "admin")
    password = os.environ.get("DEFAULT_PASSWORD", "changeme")

    user = User(username=username)
    user.set_password(password)
    session.add(user)

    session.commit()
    session.close()

    print()
    print("=" * 52)
    print("  Done!")
    print("=" * 52)
    print(f"  Store:    Dunfermline (ID 420)")
    print(f"  Admin:    {username}")
    print(f"  Password: {'(from .env)' if os.environ.get('DEFAULT_PASSWORD') else 'changeme  ← change this!'}")
    print()


if __name__ == "__main__":
    reset(skip_confirm="--yes" in sys.argv)
