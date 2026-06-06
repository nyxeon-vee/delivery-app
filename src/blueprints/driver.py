from __future__ import annotations

from datetime import datetime,timezone

from flask import Blueprint, Response, abort, jsonify, render_template, request
from flask_login import login_required
import logging

log = logging.getLogger(__name__)
from sqlalchemy import select
from sqlalchemy.orm import Session

from math import radians, sin, cos, sqrt, atan2

from database import get_session


def _haversine_metres(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Approximate distance in metres between two coordinates."""
    R = 6_371_000
    phi1, phi2 = radians(lat1), radians(lat2)
    dphi = radians(lat2 - lat1)
    dlam = radians(lng2 - lng1)
    a = sin(dphi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(dlam / 2) ** 2
    return R * 2 * atan2(sqrt(a), sqrt(1 - a))


MAX_PARK_DRIFT_METRES: int = 500   # ignore park GPS if further than this
MAX_DOOR_DRIFT_METRES: int = 200   # ignore picture GPS if further than this
from models import Order, Route, RouteStop
from services.coordinates import update_park_coordinates, update_door_coordinates

driver_bp = Blueprint("driver", __name__, url_prefix="/driver")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_route_by_qr(session: Session, qr_key: str) -> Route:
    route = session.execute(
        select(Route).where(Route.qr_key == qr_key)
    ).scalar_one_or_none()
    if not route:
        abort(404, f"No route found for QR key '{qr_key}'")
    return route  # type: ignore[return-value]


def _current_stop(route: Route) -> tuple[RouteStop, str] | None:
    """
    Return (stop, stop_type) for the next action on the route.
    stop_type is one of: "start", "delivery", "end".
    Returns None only if the entire route including end-depot is done.
    """
    stops = sorted(route.stops, key=lambda s: s.position)
    if not stops:
        return None

    first, last = stops[0], stops[-1]

    # If start depot not done, that's first
    if not first.order.is_done:
        return (first, "start")

    # Find first incomplete delivery stop
    for stop in stops[1:-1]:
        if not stop.order.is_done:
            return (stop, "delivery")

    # All deliveries done — return end depot if not done
    if not last.order.is_done:
        return (last, "end")

    return None

# ---------------------------------------------------------------------------
# Driver home — ask for qr code or manually enter
# GET /driver/
# ---------------------------------------------------------------------------
@driver_bp.route("/")
@login_required
def home() -> str:
    return render_template("driver/index.html")


# ---------------------------------------------------------------------------
# Driver home — current stop view
# GET /driver/<qr_key>
# ---------------------------------------------------------------------------

@driver_bp.route("/<qr_key>")
@login_required
def current_stop_view(qr_key: str) -> str:
    session = get_session()
    route   = _get_route_by_qr(session, qr_key)

    if not route.is_locked:
        session.close()
        abort(403, "This route is not yet available — contact your manager")

    current   = _current_stop(route)
    stop      = current[0] if current else None
    stop_type = current[1] if current else None

    # Pre-fetch all data needed by template while session is still open
    context: dict = {
        "route":     route,
        "stop_type": stop_type,
        "qr_key":    qr_key,
        "stop":      None,
        "address":   None,
        "customer":  None,
    }

    if stop:
        order   = stop.order
        address = order.address  # access while session open
        customer = order.customer

        context["stop"]     = stop
        context["address"]  = address
        context["customer"] = customer

        # Force load all address fields while session is open
        _ = address.park_lat, address.park_lng, address.door_lat, address.door_lng
        _ = address.premise, address.street, address.postcode, address.notes
        if customer:
            _ = customer.full_name, customer.phone_number

    session.close()
    return render_template("driver/current_stop.html", **context)


# ---------------------------------------------------------------------------
# Stop list  GET /driver/<qr_key>/list
# ---------------------------------------------------------------------------

@driver_bp.route("/<qr_key>/list")
@login_required
def stop_list(qr_key: str) -> str:
    session = get_session()
    route   = _get_route_by_qr(session, qr_key)

    if not route.is_locked:
        session.close()
        abort(403, "Route not available yet")

    stops_data = [
        {
            "position":       stop.position,
            "order_ref":      stop.order.order_ref,
            "premise":        stop.order.address.premise,
            "street":         stop.order.address.street,
            "postcode":       stop.order.address.postcode,
            "crates_grocery": stop.order.crates_grocery,
            "crates_chilled": stop.order.crates_chilled,
            "crates_frozen":  stop.order.crates_frozen,
            "total_crates":   stop.order.total_crates,
            "notes":          stop.order.address.notes,
            "is_done":        stop.order.is_done,
            "customer_name":  stop.order.customer.full_name if stop.order.customer else None,
            "is_depot":       stop.position == 0 or stop.position == len(route.stops) - 1,
        }
        for stop in sorted(route.stops, key=lambda s: s.position)
    ]

    total = len([s for s in stops_data if not s["is_depot"]])
    done  = len([s for s in stops_data if not s["is_depot"] and s["is_done"]])

    session.close()
    return render_template(
        "driver/stop_list.html",
        stops_data=stops_data,
        total=total,
        done=done,
        qr_key=qr_key,
    )

# ---------------------------------------------------------------------------
# Map  GET /driver/<qr_key>/map
# ---------------------------------------------------------------------------

@driver_bp.route("/<qr_key>/map")
@login_required
def stop_map(qr_key: str) -> str:
    session = get_session()
    route   = _get_route_by_qr(session, qr_key)

    if not route.is_locked:
        session.close()
        abort(403, "Route not available yet")

    stops_data = [
        {
            "position":       stop.position,
            "order_ref":      stop.order.order_ref,
            "premise":        stop.order.address.premise,
            "street":         stop.order.address.street,
            "postcode":       stop.order.address.postcode,
            "park_lat":       stop.order.address.park_lat,
            "park_lng":       stop.order.address.park_lng,
            "door_lat":       stop.order.address.door_lat,
            "door_lng":       stop.order.address.door_lng,
            "crates_grocery": stop.order.crates_grocery,
            "crates_chilled": stop.order.crates_chilled,
            "crates_frozen":  stop.order.crates_frozen,
            "total_crates":   stop.order.total_crates,
            "notes":          stop.order.address.notes,
            "is_done":        stop.order.is_done,
            "is_depot":       stop.position == 0 or stop.position == len(route.stops) - 1,
        }
        for stop in sorted(route.stops, key=lambda s: s.position)
    ]

    session.close()
    return render_template(
        "driver/map.html",
        route_index=route.route_index,
        stops_data=stops_data,
        qr_key=qr_key,
    )


# ---------------------------------------------------------------------------
# Products  GET /driver/<qr_key>/current-stop/products
# ---------------------------------------------------------------------------

@driver_bp.route("/<qr_key>/current-stop/products")
@login_required
def current_stop_products(qr_key: str) -> tuple[Response, int]:
    session = get_session()
    route   = _get_route_by_qr(session, qr_key)
    current = _current_stop(route)
    if not current:
        session.close()
        return jsonify({"error": "No active stop"}), 404
    stop = current[0]

    products = [
        {
            "name":     line.product.name,
            "barcode":  line.product.barcode,
            "quantity": line.quantity,
            "weight":   line.product.weight,
        }
        for line in stop.order.lines
    ]
    session.close()
    return jsonify({"products": products}), 200


# ---------------------------------------------------------------------------
# Park  POST /driver/<qr_key>/current-stop/park
# ---------------------------------------------------------------------------

@driver_bp.route("/<qr_key>/current-stop/park", methods=["POST"])
@login_required
def park(qr_key: str) -> tuple[Response, int]:
    """
    Record the time the driver parked and their GPS coordinates.
    Body: { "lat": float, "lng": float }
    """
    body: dict[str, object] = request.get_json(silent=True) or {}

    try:
        lat = float(body["lat"])  # type: ignore[arg-type]
        lng = float(body["lng"])  # type: ignore[arg-type]
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "lat and lng (floats) required"}), 400

    session = get_session()
    route   = _get_route_by_qr(session, qr_key)
    stop    = _current_stop(route)

    result = _current_stop(route)
    if not result:
        session.close()
        return jsonify({"error": "No active stop"}), 404
    stop = result[0]

    order = stop.order
    order.parked_at        = datetime.now(timezone.utc)
    order.park_lat_actual  = lat
    order.park_lng_actual  = lng

    # Reload address bound to this session to avoid DetachedInstanceError
    from models import Address
    address = session.get(Address, order.address_id)
    if address:
        update_park_coordinates(address, lat, lng, session)

    session.commit()
    session.close()
    return jsonify({"ok": True}), 200


# ---------------------------------------------------------------------------
# Picture  POST /driver/<qr_key>/current-stop/picture
# ---------------------------------------------------------------------------

@driver_bp.route("/<qr_key>/current-stop/picture", methods=["POST"])
@login_required
def picture(qr_key: str) -> tuple[Response, int]:
    """
    Record GPS coordinates at the moment the driver takes the proof photo.
    Body: { "lat": float, "lng": float }
    The actual image upload is handled separately (multipart/form-data).
    """
    body: dict[str, object] | None = request.get_json(silent=True)
    if not body:
        return jsonify({"error": "JSON body required"}), 400

    try:
        lat = float(body["lat"])  # type: ignore[arg-type]
        lng = float(body["lng"])  # type: ignore[arg-type]
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "lat and lng (floats) required"}), 400

    session = get_session()
    route   = _get_route_by_qr(session, qr_key)
    result2 = _current_stop(route)
    if not result2:
        session.close()
        return jsonify({"error": "No active stop"}), 404
    stop = result2[0]

    order   = stop.order
    order.picture_lat = lat
    order.picture_lng = lng

    # Reload address bound to this session to avoid DetachedInstanceError
    from models import Address
    address = session.get(Address, order.address_id)
    if address:
        update_door_coordinates(address, lat, lng, session)

    session.commit()
    session.close()
    return jsonify({"ok": True}), 200


# ---------------------------------------------------------------------------
# Mark done  POST /driver/<qr_key>/current-stop/mark-done
# ---------------------------------------------------------------------------

@driver_bp.route("/<qr_key>/current-stop/mark-done", methods=["POST"])
@login_required
def mark_done(qr_key: str) -> tuple[Response, int]:
    """
    Mark the current stop as delivered.
    Body: { "lat": float, "lng": float, "proof": "<base64 or file path>" }

    Also updates the address's average_time_parked_per_crate from real data.
    """
    body: dict[str, object] = request.get_json(silent=True) or {}

    session = get_session()
    route   = _get_route_by_qr(session, qr_key)
    current3 = _current_stop(route)
    if not current3:
        session.close()
        return jsonify({"error": "No active stop"}), 404
    stop = current3[0]

    order              = stop.order
    order.is_done      = True
    order.completed_at = datetime.now(timezone.utc)
    # For depot stops (no customer) skip time tracking
    if not order.customer_id:
        log.info(f"Depot stop {order.order_ref} marked done")
        session.commit()
        session.close()
        return jsonify({"ok": True, "next_stop": None}), 200
    log.info(f"Delivery {order.order_ref} completed")

    if "proof" in body:
        order.proof_of_delivery = str(body["proof"])

    # Update average_time_parked_per_crate from real delivery time
    if order.parked_at and order.total_crates > 0:
        completed = order.completed_at.replace(tzinfo=None)
        parked    = order.parked_at.replace(tzinfo=None)
        elapsed_seconds = int((completed - parked).total_seconds())
        from models import Address
        address = session.get(Address, order.address_id)
        if address:
            address.average_time_parked_per_crate = (
                address.average_time_parked_per_crate + elapsed_seconds // order.total_crates
            ) // 2
            session.add(address)

    session.commit()

    # Return next stop info so the driver app can update immediately
    next_result = _current_stop(route)
    next_data: dict[str, object] | None = None
    if next_result:
        next_stop, next_type = next_result
        next_order = next_stop.order
        next_addr  = next_order.address
        next_data = {
            "order_ref": next_order.order_ref,
            "stop_type": next_type,
            "address":   f"{next_addr.premise} {next_addr.street}, {next_addr.postcode}",
            "park_lat":  next_addr.park_lat,
            "park_lng":  next_addr.park_lng,
            "door_lat":  next_addr.door_lat,
            "door_lng":  next_addr.door_lng,
            "crates":    next_order.total_crates,
        }

    session.close()
    return jsonify({"ok": True, "next_stop": next_data}), 200
