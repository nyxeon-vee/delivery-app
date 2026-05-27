"""
seed.py — populate the DB with realistic test data so you can test the
driver app without building /manage first.

Usage:
    python seed.py

What it creates:
    - Store 420 with a real Dunfermline address
    - 3 customers with real-ish addresses
    - 3 products
    - 3 orders (one per customer)
    - 1 route for today, slot 08:00–10:00, locked and ready for the driver

The route QR key will be printed at the end — paste it into /driver/<key>
or scan it.

Coordinates are mocked (no API call needed) so this works offline.
Re-running will wipe and recreate all seed data cleanly.
"""

from __future__ import annotations

from datetime import date, time

from sqlalchemy import delete

from database import init_db, get_session
from models import (
    Address, Customer, Order, OrderLine,
    Product, Route, RouteStop, Store,
)

# ---------------------------------------------------------------------------
# Config — change these to match your area
# ---------------------------------------------------------------------------

TODAY      = date.today()
SLOT_START = time(8, 0)
SLOT_END   = time(10, 0)
STORE_ID   = 420

# ---------------------------------------------------------------------------
# Wipe existing seed data
# ---------------------------------------------------------------------------

def wipe(session) -> None:
    # Delete in reverse dependency order
    session.execute(delete(RouteStop))
    session.execute(delete(Route))
    session.execute(delete(OrderLine))
    session.execute(delete(Order))
    session.execute(delete(Customer))
    session.execute(delete(Store))
    session.execute(delete(Product))
    session.execute(delete(Address))
    session.commit()
    print("Wiped existing data.")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_address(
    session,
    premise: str, street: str, postcode: str,
    park_lat: float, park_lng: float,
    door_lat: float, door_lng: float,
    notes: str = "",
) -> Address:
    a = Address(
        premise=premise, street=street, postcode=postcode,
        park_lat=park_lat, park_lng=park_lng,
        door_lat=door_lat, door_lng=door_lng,
        average_time_parked_per_crate=60,
        notes=notes,
    )
    session.add(a)
    session.flush()
    return a


def make_customer(
    session, first: str, last: str, phone: str
) -> Customer:
    c = Customer(first_name=first, last_name=last, phone_number=phone)
    session.add(c)
    session.flush()
    return c


def make_order(
    session,
    ref: str,
    customer: Customer | None,
    address: Address,
    grocery: int = 0, chilled: int = 0, frozen: int = 0,
    lines: list[tuple[Product, int]] | None = None,
) -> Order:
    o = Order(
        order_ref=ref,
        customer_id=customer.id if customer else None,
        address_id=address.id,
        crates_grocery=grocery,
        crates_chilled=chilled,
        crates_frozen=frozen,
    )
    session.add(o)
    session.flush()
    for product, qty in (lines or []):
        session.add(OrderLine(order_id=o.id, product_id=product.id, quantity=qty))
    session.flush()
    return o


# ---------------------------------------------------------------------------
# Seed
# ---------------------------------------------------------------------------

def seed() -> None:
    init_db()
    session = get_session()
    wipe(session)

    # ── Store ────────────────────────────────────────────────────────────
    store_addr = make_address(
        session,
        premise="18", street="Halbeath Road", postcode="KY12 7QY",
        park_lat=56.0754, park_lng=-3.4439,
        door_lat=56.0754, door_lng=-3.4439,
        notes="Staff entrance at rear",
    )
    store = Store(id=STORE_ID, name="Dunfermline", address_id=store_addr.id)
    session.add(store)
    session.flush()

    # ── Products ─────────────────────────────────────────────────────────
    milk    = Product(name="Whole Milk 2L",      barcode=5000169000551, weight=2.1)
    bread   = Product(name="Sourdough Loaf",     barcode=5000169101252, weight=0.8)
    chicken = Product(name="Chicken Breast 1kg", barcode=5000169202152, weight=1.0)
    session.add_all([milk, bread, chicken])
    session.flush()

    # ── Customers + addresses ─────────────────────────────────────────────
    c1 = make_customer(session, "Jane",   "Smith",   "07700 900001")
    c2 = make_customer(session, "Robert", "Taylor",  "07700 900002")
    c3 = make_customer(session, "Morag",  "Campbell", "07700 900003")

    a1 = make_address(
        session,
        premise="42", street="Grange Road", postcode="KY12 8JG",
        park_lat=56.0731, park_lng=-3.4560,
        door_lat=56.0729, door_lng=-3.4558,
        notes="Ring bell — dog in garden",
    )
    a2 = make_address(
        session,
        premise="Henryson", street="Gellaty Road", postcode="KY12 0PQ",
        park_lat=56.0698, park_lng=-3.4487,
        door_lat=56.0697, door_lng=-3.4485,
    )
    a3 = make_address(
        session,
        premise="Flat 3B", street="Carnegie Drive", postcode="KY11 4TH",
        park_lat=56.0755, park_lng=-3.4510,
        door_lat=56.0753, door_lng=-3.4508,
        notes="Intercom: 3B. Leave in porch if no answer.",
    )

    # ── Orders ───────────────────────────────────────────────────────────
    date_tag = TODAY.strftime("%d%m%Y")

    depot_start = make_order(session, ref=f"DEPOT-START-{STORE_ID}-{date_tag}-R1", customer=None, address=store_addr)
    depot_end   = make_order(session, ref=f"DEPOT-END-{STORE_ID}-{date_tag}-R1",   customer=None, address=store_addr)
    o1 = make_order(
        session, ref=f"{STORE_ID}XX{date_tag}XX01",
        customer=c1, address=a1,
        grocery=2, chilled=1,
        lines=[(milk, 2), (bread, 1)],
    )
    o2 = make_order(
        session, ref=f"{STORE_ID}XX{date_tag}XX02",
        customer=c2, address=a2,
        grocery=1, frozen=2,
        lines=[(chicken, 2), (bread, 2)],
    )
    o3 = make_order(
        session, ref=f"{STORE_ID}XX{date_tag}XX03",
        customer=c3, address=a3,
        chilled=1, frozen=1,
        lines=[(milk, 1), (chicken, 1)],
    )

    # ── Route ────────────────────────────────────────────────────────────
    qr_key = Route.build_qr_key(STORE_ID, TODAY, SLOT_START, SLOT_END, 1)

    route = Route(
        store_id=STORE_ID,
        date=TODAY,
        slot_start=SLOT_START,
        slot_end=SLOT_END,
        route_index=1,
        qr_key=qr_key,
        is_locked=True,   # locked so driver app can access it immediately
    )
    session.add(route)
    session.flush()

    # Stops: depot → o1 → o2 → o3 → depot
    for pos, order in enumerate([depot_start, o1, o2, o3, depot_end]):
        session.add(RouteStop(route=route, order=order, position=pos))

    # Capture values before closing session
    store_name = store.name
    a1_full = f"{a1.premise} {a1.street}, {a1.postcode}"
    a2_full = f"{a2.premise} {a2.street}, {a2.postcode}"
    a3_full = f"{a3.premise} {a3.street}, {a3.postcode}"
    c1_name = c1.full_name
    c2_name = c2.full_name
    c3_name = c3.full_name

    session.commit()
    session.close()

    # ── Summary ──────────────────────────────────────────────────────────
    print()
    print("=" * 52)
    print("  Seed complete!")
    print("=" * 52)
    print(f"  Store:    {store_name} (ID {STORE_ID})")
    print(f"  Date:     {TODAY.strftime('%d-%m-%Y')}")
    print(f"  Slot:     {SLOT_START.strftime('%H%M')}–{SLOT_END.strftime('%H%M')}")
    print(f"  Stops:    3 deliveries")
    print()
    print(f"  Driver URL:  /driver/{qr_key}")
    print(f"  QR key:      {qr_key}")
    print("=" * 52)
    print()
    print("  Stops in order:")
    print(f"    1. {a1_full}  ({c1_name})")
    print(f"    2. {a2_full}  ({c2_name})")
    print(f"    3. {a3_full}  ({c3_name})")
    print()


if __name__ == "__main__":
    seed()
