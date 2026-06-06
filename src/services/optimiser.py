from __future__ import annotations

import os
from math import inf

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from models.address import Address
from models.drive_time import DriveTime
from models.order import Order
from models.route import Route, RouteStop, ROUTE_MAX_SECONDS

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

GOOGLE_API_KEY: str = os.environ.get("GOOGLE_API_KEY", "")
DISTANCE_MATRIX_URL: str = "https://maps.googleapis.com/maps/api/distancematrix/json"
COORD_PRECISION: int = 5       # decimal places for cache key (~1m precision)
REQUEST_TIMEOUT: int = 10
LOADING_TIME_SECONDS: int = 20 * 60  # 20 min van loading, deducted from window

# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class OptimiserError(Exception):
    pass

class DriveTimeError(OptimiserError):
    pass

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

Coord = tuple[float, float]  # (lat, lng)

# ---------------------------------------------------------------------------
# Coordinate helpers
# ---------------------------------------------------------------------------

def _round_coord(c: Coord) -> Coord:
    return (round(c[0], COORD_PRECISION), round(c[1], COORD_PRECISION))

def _coord_for(address: Address) -> Coord:
    if address.door_lat is None or address.door_lng is None:
        raise OptimiserError(
            f"Address '{address.full}' has no coordinates — run geocoding first."
        )
    return (address.door_lat, address.door_lng)

# ---------------------------------------------------------------------------
# Drive time — cache layer
# ---------------------------------------------------------------------------

def _cache_lookup(origin: Coord, dest: Coord, session: Session) -> int | None:
    o = _round_coord(origin)
    d = _round_coord(dest)
    row = session.execute(
        select(DriveTime).where(
            DriveTime.origin_lat == o[0],
            DriveTime.origin_lng == o[1],
            DriveTime.dest_lat  == d[0],
            DriveTime.dest_lng  == d[1],
        )
    ).scalar_one_or_none()
    return row.duration_seconds if row else None

def _cache_store(
    origin: Coord, dest: Coord,
    duration_seconds: int, distance_metres: int,
    session: Session,
) -> None:
    o = _round_coord(origin)
    d = _round_coord(dest)
    # Check if already exists before inserting — works on both SQLite and PostgreSQL
    existing = _cache_lookup(o, d, session)
    if existing is not None:
        return
    row = DriveTime(
        origin_lat=o[0], origin_lng=o[1],
        dest_lat=d[0],   dest_lng=d[1],
        duration_seconds=duration_seconds,
        distance_metres=distance_metres,
    )
    session.add(row)
    session.commit()

# ---------------------------------------------------------------------------
# Google Distance Matrix API
# ---------------------------------------------------------------------------
MAX_ELEMENTS_PER_REQUEST: int = 100
MAX_ORIGINS_PER_REQUEST: int  = 10
MAX_DESTS_PER_REQUEST: int    = 10

def _fetch_matrix(
    origins: list[Coord], destinations: list[Coord]
) -> list[list[tuple[int, int]]]:
    """
    Call Google Distance Matrix API, chunking if needed to stay under
    the 100-element (10x10) limit per request.
    """
    if not GOOGLE_API_KEY:
        raise DriveTimeError("GOOGLE_API_KEY environment variable is not set.")

    def fmt(coords: list[Coord]) -> str:
        return "|".join(f"{lat},{lng}" for lat, lng in coords)

    # Pre-allocate results grid
    results: list[list[tuple[int, int] | None]] = [
        [None] * len(destinations) for _ in range(len(origins))
    ]

    # Chunk origins and destinations into batches of 10
    for o_start in range(0, len(origins), MAX_ORIGINS_PER_REQUEST):
        o_chunk = origins[o_start:o_start + MAX_ORIGINS_PER_REQUEST]

        for d_start in range(0, len(destinations), MAX_DESTS_PER_REQUEST):
            d_chunk = destinations[d_start:d_start + MAX_DESTS_PER_REQUEST]

            try:
                resp = requests.get(
                    DISTANCE_MATRIX_URL,
                    params={
                        "origins":      fmt(o_chunk),
                        "destinations": fmt(d_chunk),
                        "key":          GOOGLE_API_KEY,
                        "units":        "metric",
                        "region":       "gb",
                    },
                    timeout=REQUEST_TIMEOUT,
                )
            except requests.RequestException as exc:
                raise DriveTimeError(f"Network error: {exc}") from exc

            if not resp.ok:
                raise DriveTimeError(f"Distance Matrix API HTTP {resp.status_code}: {resp.text[:200]}")

            data: dict[str, object] = resp.json()
            if data.get("status") != "OK":
                raise DriveTimeError(
                    f"Distance Matrix API error: {data.get('status')} — {data.get('error_message', '')}"
                )

            for row_pos, row in enumerate(data["rows"]):
                for col_pos, element in enumerate(row["elements"]):
                    if element["status"] != "OK":
                        raise DriveTimeError(
                            f"No route found for a stop pair (status: {element['status']})"
                        )
                    results[o_start + row_pos][d_start + col_pos] = (
                        int(element["duration"]["value"]),
                        int(element["distance"]["value"]),
                    )

    # Type-safe cast — all cells should be filled
    return results  # type: ignore[return-value]

# ---------------------------------------------------------------------------
# Build full N×N drive-time matrix (with cache)
# ---------------------------------------------------------------------------

def _build_matrix(addresses: list[Address], session: Session) -> list[list[int]]:
    n = len(addresses)
    matrix: list[list[int]] = [[0] * n for _ in range(n)]

    missing_pairs: list[tuple[int, int]] = []

    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            cached = _cache_lookup(_coord_for(addresses[i]), _coord_for(addresses[j]), session)
            if cached is not None:
                matrix[i][j] = cached
            else:
                missing_pairs.append((i, j))

    if missing_pairs:
        origin_idxs = sorted({i for i, _ in missing_pairs})
        dest_idxs   = sorted({j for _, j in missing_pairs})

        origins = [_coord_for(addresses[i]) for i in origin_idxs]
        dests   = [_coord_for(addresses[j]) for j in dest_idxs]

        api_matrix = _fetch_matrix(origins, dests)

        for row_pos, i in enumerate(origin_idxs):
            for col_pos, j in enumerate(dest_idxs):
                if i == j:
                    continue
                duration, distance = api_matrix[row_pos][col_pos]
                matrix[i][j] = duration
                _cache_store(
                    _coord_for(addresses[i]),
                    _coord_for(addresses[j]),
                    duration, distance, session,
                )

    return matrix

# ---------------------------------------------------------------------------
# Nearest-neighbour TSP
# ---------------------------------------------------------------------------

def _nearest_neighbour(
    matrix: list[list[int]],
    start: int = 0,
    end: int | None = None,
) -> list[int]:
    """
    Greedy nearest-neighbour starting and ending at fixed depot indices.
    Returns ordered list of matrix indices.
    """
    n = len(matrix)
    if end is None:
        end = n - 1

    tour = [start]
    remaining = set(range(1, n - 1))  # free stops between depot bookends
    current = start

    while remaining:
        nearest = min(remaining, key=lambda j: matrix[current][j])
        tour.append(nearest)
        remaining.remove(nearest)
        current = nearest

    tour.append(end)
    return tour

# ---------------------------------------------------------------------------
# Route duration calculator
# ---------------------------------------------------------------------------

def _route_duration(
    order_sequence: list[Order],
    matrix: list[list[int]],
    index_map: dict[int, int],
) -> int:
    """Total route seconds: loading + drive times + dwell times."""
    total = LOADING_TIME_SECONDS
    for i in range(len(order_sequence) - 1):
        a = index_map[order_sequence[i].id]
        b = index_map[order_sequence[i + 1].id]
        total += matrix[a][b]
        if 0 < i < len(order_sequence) - 2:
            total += order_sequence[i + 1].estimated_stop_seconds
    return total


# ---------------------------------------------------------------------------
# Cheap insert: find best position for a new stop without full API call
# ---------------------------------------------------------------------------

def insert_stop(route: Route, new_order: Order, session: Session) -> int:
    """
    Find the best position to insert new_order into route using a
    cheapest-insertion heuristic.

    Uses cached drive times only — no API calls. Falls back to
    straight-line haversine distance for uncached pairs so it always
    completes instantly.

    Returns the position index the stop was inserted at.
    Does NOT commit — caller is responsible.
    """
    from math import radians, sin, cos, sqrt, atan2

    def _straight_line(a: Address, b: Address) -> float:
        if (a.door_lat is None or a.door_lng is None
                or b.door_lat is None or b.door_lng is None):
            return float("inf")
        R = 6_371_000
        lat1, lng1 = radians(a.door_lat), radians(a.door_lng)
        lat2, lng2 = radians(b.door_lat), radians(b.door_lng)
        dlat = lat2 - lat1
        dlng = lng2 - lng1
        a_ = sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlng/2)**2
        return R * 2 * atan2(sqrt(a_), sqrt(1 - a_))

    def _cost(a: Address, b: Address) -> float:
        try:
            o = _round_coord(_coord_for(a))
            d = _round_coord(_coord_for(b))
            cached = _cache_lookup(o, d, session)
            if cached is not None:
                return float(cached)
        except OptimiserError:
            pass
        return _straight_line(a, b)

    stops = sorted(route.stops, key=lambda s: s.position)

    if len(stops) <= 2:
        best_pos = 1
    else:
        new_addr = new_order.address
        best_pos = 1
        best_cost = float("inf")

        for i in range(len(stops) - 1):
            a_addr = stops[i].order.address
            b_addr = stops[i + 1].order.address
            detour = _cost(a_addr, new_addr) + _cost(new_addr, b_addr) - _cost(a_addr, b_addr)
            if detour < best_cost:
                best_cost = detour
                best_pos  = i + 1

    for stop in stops:
        if stop.position >= best_pos:
            stop.position += 1
            session.add(stop)

    return best_pos

# ---------------------------------------------------------------------------
# Public: optimise a route
# ---------------------------------------------------------------------------

def optimise_route(route: Route, session: Session) -> dict[str, object]:
    """
    Reorder stops for minimum drive time. Depot (store) stops are fixed
    at first and last position. Stops exceeding ROUTE_MAX_SECONDS are
    flagged with is_flagged=True for the caller to reassign.

    Returns summary: total_seconds, is_over_capacity, flagged_count, order.
    """
    stops = sorted(route.stops, key=lambda s: s.position)
    orders = [s.order for s in stops]

    if len(orders) <= 2:
        return {
            "total_seconds": 0,
            "is_over_capacity": False,
            "flagged_count": 0,
            "order": [o.order_ref for o in orders],
        }

    addresses  = [o.address for o in orders]
    index_map: dict[int, int] = {o.id: i for i, o in enumerate(orders)}
    matrix     = _build_matrix(addresses, session)
    tour       = _nearest_neighbour(matrix, start=0, end=len(orders) - 1)
    optimised  = [orders[i] for i in tour]

    cumulative: int = LOADING_TIME_SECONDS
    flagged_ids: set[int] = set()

    for i in range(len(optimised) - 1):
        a = index_map[optimised[i].id]
        b = index_map[optimised[i + 1].id]
        cumulative += matrix[a][b]
        if 0 < i < len(optimised) - 2:
            cumulative += optimised[i + 1].estimated_stop_seconds
        if cumulative > ROUTE_MAX_SECONDS and i < len(optimised) - 2:
            flagged_ids.add(optimised[i + 1].id)

    for new_pos, order in enumerate(optimised):
        stop = next(s for s in stops if s.order_id == order.id)
        stop.position   = new_pos
        stop.is_flagged = order.id in flagged_ids
        session.add(stop)

    session.commit()

    return {
        "total_seconds":    cumulative,
        "is_over_capacity": len(flagged_ids) > 0,
        "flagged_count":    len(flagged_ids),
        "order":            [o.order_ref for o in optimised],
    }

# ---------------------------------------------------------------------------
# Public: reassign flagged stops to other routes / create new ones
# ---------------------------------------------------------------------------

def reassign_flagged_stops(
    route: Route,
    all_slot_routes: list[Route],
    session: Session,
) -> list[Route]:
    """
    Move flagged stops off `route` into other routes in the same slot.
    Creates a new route if none have capacity.
    Returns list of routes modified or created.
    """
    flagged_stops = [s for s in route.stops if s.is_flagged]
    if not flagged_stops:
        return []

    modified: list[Route] = []

    for stop in flagged_stops:
        placed = False

        for candidate in all_slot_routes:
            if candidate.id == route.id or candidate.is_locked:
                continue

            candidate_orders   = [s.order for s in candidate.stops]
            candidate_addresses = [o.address for o in candidate_orders]
            candidate_matrix   = _build_matrix(candidate_addresses, session)
            candidate_index_map: dict[int, int] = {
                o.id: i for i, o in enumerate(candidate_orders)
            }
            test_orders  = candidate_orders[:-1] + [stop.order] + candidate_orders[-1:]
            test_duration = _route_duration(test_orders, candidate_matrix, candidate_index_map)

            if test_duration <= ROUTE_MAX_SECONDS:
                route.stops.remove(stop)
                stop.route_id   = candidate.id
                stop.is_flagged = False
                candidate.stops.append(stop)
                session.add(stop)
                optimise_route(candidate, session)
                modified.append(candidate)
                placed = True
                break

        if not placed:
            modified.append(_create_overflow_route(route, stop, session))

    optimise_route(route, session)
    session.commit()
    return modified


def _create_overflow_route(
    source: Route, stop: RouteStop, session: Session
) -> Route:
    """Create a new route in the same slot for a stop with no room elsewhere."""
    existing = session.execute(
        select(Route.route_index).where(
            Route.store_id   == source.store_id,
            Route.date       == source.date,
            Route.slot_start == source.slot_start,
        )
    ).scalars().all()

    next_index = max(existing, default=0) + 1

    new_route = Route(
        store_id    = source.store_id,
        date        = source.date,
        slot_start  = source.slot_start,
        slot_end    = source.slot_end,
        route_index = next_index,
        qr_key      = Route.build_qr_key(
            source.store_id, source.date,
            source.slot_start, source.slot_end, next_index,
        ),
    )
    session.add(new_route)
    session.flush()

    source.stops.remove(stop)
    stop.route_id   = new_route.id
    stop.is_flagged = False
    stop.position   = 1
    new_route.stops.append(stop)
    session.add(stop)
    session.commit()
    return new_route
