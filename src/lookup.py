"""
lookup.py — quick order lookup tool.

Usage:
    python lookup.py <order_ref>

Example:
    python lookup.py 420XX27052026XX01

Shows order details and saves proof of delivery image to ./pod_<order_ref>.jpg
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path

from database import init_db, get_session
from models import Order
from sqlalchemy import select


def lookup(order_ref: str) -> None:
    init_db()
    session = get_session()

    order = session.execute(
        select(Order).where(Order.order_ref == order_ref)
    ).scalar_one_or_none()

    if not order:
        print(f"No order found with ref: {order_ref}")
        session.close()
        return

    # ── Order details ──────────────────────────────────────────────────
    print()
    print("=" * 52)
    print(f"  Order: {order.order_ref}")
    print("=" * 52)

    if order.customer_id:
        c = order.customer
        print(f"  Customer:  {c.full_name}")
        print(f"  Phone:     {c.phone_number}")
    else:
        print("  Customer:  Depot order")

    a = order.address
    print(f"  Address:   {a.premise} {a.street}, {a.postcode}")

    print(f"  Grocery:   {order.crates_grocery}")
    print(f"  Chilled:   {order.crates_chilled}")
    print(f"  Frozen:    {order.crates_frozen}")
    print(f"  Total:     {order.total_crates} crates")
    print()
    print(f"  Done:      {'✓ Yes' if order.is_done else '✗ No'}")

    if order.parked_at:
        print(f"  Parked at: {order.parked_at.strftime('%H:%M:%S')}")
    if order.completed_at:
        print(f"  Completed: {order.completed_at.strftime('%H:%M:%S')}")

    if order.park_lat_actual and order.park_lng_actual:
        print(f"  Park GPS:  {order.park_lat_actual}, {order.park_lng_actual}")
    if order.picture_lat and order.picture_lng:
        print(f"  Photo GPS: {order.picture_lat}, {order.picture_lng}")

    # ── Proof of delivery ──────────────────────────────────────────────
    print()
    if not order.proof_of_delivery:
        print("  Proof of delivery: None")
    else:
        pod = order.proof_of_delivery

        # Strip data URI prefix if present: "data:image/jpeg;base64,..."
        if pod.startswith("data:"):
            header, pod = pod.split(",", 1)
            ext = header.split("/")[1].split(";")[0]  # e.g. "jpeg"
        else:
            ext = "jpg"

        try:
            img_bytes = base64.b64decode(pod)
            out_path  = Path(f"pod_{order_ref}.{ext}")
            out_path.write_bytes(img_bytes)
            print(f"  Proof of delivery: saved to {out_path.resolve()}")
        except Exception as e:
            print(f"  Proof of delivery: could not decode image ({e})")
            print(f"  Raw value (first 80 chars): {order.proof_of_delivery[:80]}")

    print("=" * 52)
    print()
    session.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python lookup.py <order_ref>")
        print("Example: python lookup.py 420XX27052026XX01")
        sys.exit(1)

    lookup(sys.argv[1])
