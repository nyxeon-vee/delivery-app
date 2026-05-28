from __future__ import annotations
from services.optimiser import _build_matrix, _coord_for
from datetime import date, time, datetime, timedelta
import json
from flask import Blueprint, Response, abort, jsonify, redirect, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
import qrcode
import base64
from io import BytesIO
from datetime import timezone
import qrcode
from zoneinfo import ZoneInfo
from database import get_session
from models import Address, Customer, Order, Route, RouteStop, Store
from services.coordinates import CoordinateError, get_coordinates
from services.optimiser import OptimiserError, optimise_route, reassign_flagged_stops

manage_bp = Blueprint("manage", __name__, url_prefix="/manage")


LOCAL_TZ = ZoneInfo("Europe/London")
# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fmt_local(dt) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        # SQLite strips tzinfo — assume UTC and convert to local
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(LOCAL_TZ).strftime('%H:%M')

def _parse_date(date_str: str) -> date:
    try:
        return date.fromisoformat("-".join(reversed(date_str.split("-"))))
    except ValueError:
        abort(400, f"Invalid date format '{date_str}', expected DD-MM-YYYY")


def _parse_slot(slot_str: str) -> tuple[time, time]:
    try:
        start_str, end_str = slot_str.split("-")
        return time(int(start_str[:2]), int(start_str[2:])), time(int(end_str[:2]), int(end_str[2:]))
    except (ValueError, IndexError):
        abort(400, f"Invalid slot format '{slot_str}', expected HHMM-HHMM")

def _predicted_arrivals(route: Route, session: Session) -> dict[int, str]:
    stops = sorted(route.stops, key=lambda s: s.position)
    delivery_stops = stops[1:-1]
    if not delivery_stops:
        return {}

    # Build drive time matrix for all stops including depot
    all_stops = stops  # include depot start and end
    addresses = [s.order.address for s in all_stops]

    try:
        matrix = _build_matrix(addresses, session)
    except Exception:
        matrix = None  # fall back to dwell-only if matrix fails

    current = datetime.combine(route.date, route.slot_start) + timedelta(minutes=20)
    arrivals: dict[int, str] = {}

    for i, stop in enumerate(delivery_stops):
        arrivals[stop.position] = current.strftime("%H:%M")

        dwell = timedelta(seconds=stop.order.estimated_stop_seconds)

        if matrix:
            # i+1 because all_stops[0] is depot, delivery_stops[i] is all_stops[i+1]
            from_idx = i + 1
            to_idx   = i + 2  # next stop (or end depot)
            if to_idx < len(all_stops):
                drive_seconds = matrix[from_idx][to_idx]
                current += dwell + timedelta(seconds=drive_seconds)
            else:
                current += dwell
        else:
            current += dwell

    return arrivals

def _get_route_or_404(
    session: Session, store_id: int, route_date: date,
    slot_start: time, slot_end: time, route_index: int,
) -> Route:
    route = session.execute(
        select(Route)
        .where(
            Route.store_id == store_id, Route.date == route_date,
            Route.slot_start == slot_start, Route.slot_end == slot_end,
            Route.route_index == route_index,
        )
        .options(
            selectinload(Route.stops).selectinload(RouteStop.order).selectinload(Order.address),
            selectinload(Route.stops).selectinload(RouteStop.order).selectinload(Order.customer),
        )
    ).scalar_one_or_none()
    if not route:
        abort(404, "Route not found")
    return route  # type: ignore[return-value]


def _slot_routes(
    session: Session, store_id: int, route_date: date,
    slot_start: time, slot_end: time,
) -> list[Route]:
    return list(session.execute(
        select(Route)
        .where(
            Route.store_id == store_id, Route.date == route_date,
            Route.slot_start == slot_start, Route.slot_end == slot_end,
        )
        .order_by(Route.route_index)
        .options(
            selectinload(Route.stops).selectinload(RouteStop.order).selectinload(Order.address),
            selectinload(Route.stops).selectinload(RouteStop.order).selectinload(Order.customer),
        )
    ).scalars().all())


def _all_day_routes(session: Session, store_id: int, route_date: date) -> list[Route]:
    return list(session.execute(
        select(Route)
        .where(Route.store_id == store_id, Route.date == route_date)
        .order_by(Route.slot_start, Route.route_index)
        .options(
            selectinload(Route.stops).selectinload(RouteStop.order).selectinload(Order.address),
            selectinload(Route.stops).selectinload(RouteStop.order).selectinload(Order.customer),
        )
    ).scalars().all())


def _get_or_create_store_order(
    store: Store, route_date: date, session: Session,
    role: str = "start", route_index: int = 1
) -> Order:
    """One depot order per route per role — never shared between routes."""
    ref = f"DEPOT-{role.upper()}-{store.id}-{route_date.strftime('%d%m%Y')}-R{route_index}"
    existing = session.execute(
        select(Order).where(Order.order_ref == ref)
    ).scalar_one_or_none()
    if existing:
        return existing
    order = Order(
        order_ref=ref, customer_id=None,
        address_id=store.address_id,
        crates_grocery=0, crates_chilled=0, crates_frozen=0,
    )
    session.add(order)
    session.flush()
    return order


def _unassigned_orders(session: Session, store_id: int, route_date: date) -> list[Order]:
    """Orders for this store/date that are not yet on any route."""
    date_tag = route_date.strftime("%d%m%Y")
    # All orders assigned to routes on this date
    assigned_ids = set(session.execute(
        select(RouteStop.order_id)
        .join(Route)
        .where(Route.store_id == store_id, Route.date == route_date)
    ).scalars().all())

    return list(session.execute(
        select(Order)
        .where(
            Order.order_ref.like(f"{store_id}XX{date_tag}%"),
            ~Order.id.in_(assigned_ids) if assigned_ids else True,
        )
        .options(
            selectinload(Order.address),
            selectinload(Order.customer),
        )
    ).scalars().all())


def _group_by_slot(routes: list[Route]) -> dict[str, dict]:
    """Group routes by slot key, returning ordered dict."""
    slots: dict[str, dict] = {}
    for route in routes:
        key = f"{route.slot_start.strftime('%H%M')}-{route.slot_end.strftime('%H%M')}"
        if key not in slots:
            slots[key] = {
                "label": f"{route.slot_start.strftime('%H:%M')}–{route.slot_end.strftime('%H:%M')}",
                "slot_start": route.slot_start,
                "slot_end":   route.slot_end,
                "routes":     [],
            }
        slots[key]["routes"].append(route)
    return slots


# ---------------------------------------------------------------------------
# /manage  — store + date picker
# ---------------------------------------------------------------------------

@manage_bp.route("/")
def index() -> str:
    session = get_session()
    stores  = list(session.execute(select(Store)).scalars().all())
    today   = date.today().strftime("%Y-%m-%d")
    session.close()
    return render_template("manage/index.html", stores=stores, today=today)


# ---------------------------------------------------------------------------
# /manage/<store>/<date>  — day overview
# ---------------------------------------------------------------------------

@manage_bp.route("/<int:store_id>/<date_str>")
def day_view(store_id: int, date_str: str) -> str:
    route_date = _parse_date(date_str)
    session    = get_session()
    store      = session.get(Store, store_id) or abort(404, "Store not found")
    routes     = _all_day_routes(session, store_id, route_date)
    slots      = _group_by_slot(routes)
    unassigned = _unassigned_orders(session, store_id, route_date)
    session.close()
    return render_template(
        "manage/day.html",
        store=store, date_str=date_str,
        slots=slots, unassigned=unassigned,
    )


# ---------------------------------------------------------------------------
# /manage/<store>/<date>/<slot>  — slot detail
# ---------------------------------------------------------------------------

@manage_bp.route("/<int:store_id>/<date_str>/<slot_str>")
def slot_overview(store_id: int, date_str: str, slot_str: str) -> str:
    route_date           = _parse_date(date_str)
    slot_start, slot_end = _parse_slot(slot_str)
    session = get_session()
    store   = session.get(Store, store_id) or abort(404, "Store not found")
    routes  = _slot_routes(session, store_id, route_date, slot_start, slot_end)
    predicted = {route.route_index: _predicted_arrivals(route, session) for route in routes}
    drive_seconds: dict[int, dict[int, int]] = {}
    for route in routes:
        stops = sorted(route.stops, key=lambda s: s.position)
        delivery_stops = stops[1:-1]
        addresses = [s.order.address for s in stops]
        try:
            matrix = _build_matrix(addresses, session)
            drive_seconds[route.route_index] = {
                stop.position: matrix[i + 1][i + 2]
                for i, stop in enumerate(delivery_stops)
                if i + 2 < len(stops)
            }
        except Exception:
            drive_seconds[route.route_index] = {}
    session.close()
    actual = {
    route.route_index: {
        stop.position: _fmt_local(stop.order.completed_at)
        for stop in route.stops
        if stop.order.completed_at
    }
    for route in routes
}
    
    routes_json = json.dumps([
        {
            "index":     route.route_index,
            "is_locked": route.is_locked,
            "stops": [
                {
                    "position": stop.position,
                    "premise":  stop.order.address.premise,
                    "street":   stop.order.address.street,
                    "postcode": stop.order.address.postcode,
                    "park_lat": stop.order.address.park_lat or 0,
                    "park_lng": stop.order.address.park_lng or 0,
                    "done":     stop.order.is_done,
                    "flagged":  stop.is_flagged,
                }
                for stop in sorted(route.stops, key=lambda s: s.position)
                if 0 < stop.position < len(route.stops) - 1
            ],
        }
        for route in routes
    ])
    return render_template(
        "manage/slot_overview.html",
        store=store, date_str=date_str, slot_str=slot_str, drive_seconds=drive_seconds,
        slot_start=slot_start, slot_end=slot_end,actual=actual,
        routes=routes, predicted=predicted, routes_json=routes_json,
    )

# ---------------------------------------------------------------------------
# Add route  POST /manage/<store>/<date>/<slot>/add_route
# ---------------------------------------------------------------------------

@manage_bp.route("/<int:store_id>/<date_str>/<slot_str>/add_route", methods=["POST"])
def add_route(store_id: int, date_str: str, slot_str: str) -> tuple[Response, int]:
    route_date           = _parse_date(date_str)
    slot_start, slot_end = _parse_slot(slot_str)
    session = get_session()
    store   = session.get(Store, store_id) or abort(404, "Store not found")
    existing   = _slot_routes(session, store_id, route_date, slot_start, slot_end)
    next_index = max((r.route_index for r in existing), default=0) + 1
    route = Route(
        store_id=store_id, date=route_date,
        slot_start=slot_start, slot_end=slot_end,
        route_index=next_index,
        qr_key=Route.build_qr_key(store_id, route_date, slot_start, slot_end, next_index),
    )
    session.add(route)
    session.flush()
    depot_start = _get_or_create_store_order(store, route_date, session, role="start", route_index=next_index)
    depot_end   = _get_or_create_store_order(store, route_date, session, role="end",   route_index=next_index)
    session.add(RouteStop(route=route, order=depot_start, position=0))
    session.add(RouteStop(route=route, order=depot_end,   position=1))
    session.commit()
    session.close()
    return jsonify({"ok": True, "route_index": next_index}), 201


# ---------------------------------------------------------------------------
# Add order  POST /manage/<store>/<date>/add_order
# ---------------------------------------------------------------------------

@manage_bp.route("/<int:store_id>/<date_str>/add_order", methods=["POST"])
def add_order(store_id: int, date_str: str) -> tuple[Response, int]:
    route_date = _parse_date(date_str)
    body: dict[str, object] = request.get_json(silent=True) or {}

    # Validate required fields
    required = ["first_name", "last_name", "phone", "premise", "street", "postcode"]
    missing = [f for f in required if not body.get(f)]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    session = get_session()

    # Address — reuse if same premise+postcode exists
    address = session.execute(
        select(Address).where(
            Address.premise  == str(body["premise"]),
            Address.postcode == str(body["postcode"]).upper().strip(),
        )
    ).scalar_one_or_none()

    if not address:
        address = Address(
            premise  = str(body["premise"]),
            street   = str(body["street"]),
            postcode = str(body["postcode"]).upper().strip(),
            notes    = str(body.get("notes", "")),
        )
        session.add(address)
        session.flush()

    # Geocode if missing
    try:
        get_coordinates(address, session)
    except CoordinateError as exc:
        session.close()
        return jsonify({"error": f"Geocoding failed: {exc}"}), 502

    # Customer — reuse if same name+phone exists
    customer = session.execute(
        select(Customer).where(Customer.phone_number == str(body["phone"]))
    ).scalar_one_or_none()

    if not customer:
        customer = Customer(
            first_name   = str(body["first_name"]),
            middle_name  = str(body["middle_name"]) if body.get("middle_name") else None,
            last_name    = str(body["last_name"]),
            phone_number = str(body["phone"]),
        )
        session.add(customer)
        session.flush()

    # Build order ref: STOREID XX DDMMYYYY XX sequence
    date_tag = route_date.strftime("%d%m%Y")
    existing_count = session.execute(
        select(Order).where(Order.order_ref.like(f"{store_id}XX{date_tag}%"))
    ).scalars().all()
    seq = len(existing_count) + 1
    order_ref = f"{store_id}XX{date_tag}XX{seq:02d}"

    order = Order(
        order_ref      = order_ref,
        customer_id    = customer.id,
        address_id     = address.id,
        crates_grocery = int(body.get("crates_grocery", 0)),
        crates_chilled = int(body.get("crates_chilled", 0)),
        crates_frozen  = int(body.get("crates_frozen",  0)),
    )
    session.add(order)
    session.commit()

    result = {
        "ok":        True,
        "order_id":  order.id,
        "order_ref": order_ref,
    }
    session.close()
    return jsonify(result), 201


# ---------------------------------------------------------------------------
# Add stop to route  POST /manage/<store>/<date>/<slot>/<index>/add_stop
# ---------------------------------------------------------------------------

@manage_bp.route(
    "/<int:store_id>/<date_str>/<slot_str>/<int:route_index>/add_stop",
    methods=["POST"],
)
def add_stop(
    store_id: int, date_str: str, slot_str: str, route_index: int
) -> tuple[Response, int]:
    body: dict[str, object] = request.get_json(silent=True) or {}
    order_id = body.get("order_id")
    if not isinstance(order_id, int):
        return jsonify({"error": "order_id (int) required"}), 400

    route_date           = _parse_date(date_str)
    slot_start, slot_end = _parse_slot(slot_str)
    session = get_session()
    route   = _get_route_or_404(session, store_id, route_date, slot_start, slot_end, route_index)

    if route.is_locked:
        session.close()
        return jsonify({"error": "Route is locked"}), 409

    order = session.get(Order, order_id)
    if not order:
        session.close()
        return jsonify({"error": f"Order {order_id} not found"}), 404

    try:
        get_coordinates(order.address, session)
    except CoordinateError as exc:
        session.close()
        return jsonify({"error": f"Geocoding failed: {exc}"}), 502

    # Insert before the end-depot stop, not after it
    last_pos  = max(s.position for s in route.stops)
    depot_end = next(s for s in route.stops if s.position == last_pos)
    depot_end.position = last_pos + 1
    # New stop goes at last_pos (one before the new end-depot position)
    session.add(RouteStop(route=route, order=order, position=last_pos))
    session.flush()
    # Renumber cleanly so positions are 0,1,2...n
    for i, s in enumerate(sorted(route.stops, key=lambda s: s.position)):
        s.position = i
    session.flush()

    try:
        result = optimise_route(route, session)
    except OptimiserError as exc:
        session.close()
        return jsonify({"error": f"Optimiser error: {exc}"}), 502

    session.close()
    return jsonify({"ok": True, "optimise_result": result}), 201


# ---------------------------------------------------------------------------
# Remove stop  DELETE /manage/<store>/<date>/<slot>/<index>/remove_stop/<pos>
# ---------------------------------------------------------------------------

@manage_bp.route(
    "/<int:store_id>/<date_str>/<slot_str>/<int:route_index>/remove_stop/<int:stop_index>",
    methods=["DELETE"],
)
def remove_stop(
    store_id: int, date_str: str, slot_str: str,
    route_index: int, stop_index: int,
) -> tuple[Response, int]:
    route_date           = _parse_date(date_str)
    slot_start, slot_end = _parse_slot(slot_str)
    session = get_session()
    route   = _get_route_or_404(session, store_id, route_date, slot_start, slot_end, route_index)

    if route.is_locked:
        session.close()
        return jsonify({"error": "Route is locked"}), 409

    stops = sorted(route.stops, key=lambda s: s.position)
    if stop_index <= 0 or stop_index >= len(stops) - 1:
        session.close()
        return jsonify({"error": "Cannot remove depot stops"}), 400

    session.delete(stops[stop_index])
    session.flush()
    for i, s in enumerate(sorted(
        [s for s in route.stops if s.id != stops[stop_index].id],
        key=lambda s: s.position
    )):
        s.position = i
    session.commit()
    session.close()
    return jsonify({"ok": True}), 200


# ---------------------------------------------------------------------------
# Optimise  POST /manage/<store>/<date>/<slot>/<index>/optimise
# ---------------------------------------------------------------------------

@manage_bp.route(
    "/<int:store_id>/<date_str>/<slot_str>/<int:route_index>/optimise",
    methods=["POST"],
)
def optimise(
    store_id: int, date_str: str, slot_str: str, route_index: int
) -> tuple[Response, int]:
    route_date           = _parse_date(date_str)
    slot_start, slot_end = _parse_slot(slot_str)
    session = get_session()
    route   = _get_route_or_404(session, store_id, route_date, slot_start, slot_end, route_index)

    if route.is_locked:
        session.close()
        return jsonify({"error": "Route is locked"}), 409

    try:
        result = optimise_route(route, session)
        if result["is_over_capacity"]:
            all_routes = _slot_routes(session, store_id, route_date, slot_start, slot_end)
            reassign_flagged_stops(route, all_routes, session)
    except OptimiserError as exc:
        session.close()
        return jsonify({"error": str(exc)}), 502

    session.close()
    return jsonify({"ok": True, "result": result}), 200


# ---------------------------------------------------------------------------
# Lock  POST /manage/<store>/<date>/<slot>/<index>/lock
# ---------------------------------------------------------------------------

@manage_bp.route(
    "/<int:store_id>/<date_str>/<slot_str>/<int:route_index>/lock",
    methods=["POST"],
)
def lock_route(
    store_id: int, date_str: str, slot_str: str, route_index: int
) -> tuple[Response, int]:
    route_date           = _parse_date(date_str)
    slot_start, slot_end = _parse_slot(slot_str)
    session = get_session()
    route   = _get_route_or_404(session, store_id, route_date, slot_start, slot_end, route_index)

    if any(s.is_flagged for s in route.stops):
        session.close()
        return jsonify({"error": "Route has flagged stops — resolve overflows first"}), 409

    route.is_locked = True
    session.commit()
    session.close()
    return jsonify({"ok": True}), 200


# ---------------------------------------------------------------------------
# Print  GET /manage/<store>/<date>/<slot>/<index>/print
# ---------------------------------------------------------------------------

def _make_qr_b64(data: str) -> str:
    """Generate a QR code and return it as a base64-encoded PNG string."""
    qr  = qrcode.QRCode(box_size=6, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


@manage_bp.route("/<int:store_id>/<date_str>/<slot_str>/<int:route_index>/print")
def print_route(
    store_id: int, date_str: str, slot_str: str, route_index: int
) -> str:
    route_date           = _parse_date(date_str)
    slot_start, slot_end = _parse_slot(slot_str)
    session = get_session()
    store   = session.get(Store, store_id) or abort(404, "Store not found")
    route   = _get_route_or_404(session, store_id, route_date, slot_start, slot_end, route_index)

    # Delivery stops only, reversed for last-in-first-out loading order
    stops = sorted(route.stops, key=lambda s: s.position)
    delivery_stops = list(reversed(stops[1:-1]))

    # QR encodes the driver URL for this route
    qr_url  = f"https://th3c4t:5000/driver/{route.qr_key}"
    qr_b64  = _make_qr_b64(qr_url)

    session.close()
    return render_template(
        "manage/print.html",
        store=store,
        route=route,
        date_str=date_str,
        slot_str=slot_str,
        delivery_stops=delivery_stops,
        qr_b64=qr_b64,
        qr_url=qr_url,
        now=datetime.utcnow().strftime("%d/%m/%Y %H:%M"),
    )

