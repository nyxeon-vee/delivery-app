from __future__ import annotations

from math import atan2, cos, radians, sin, sqrt
import requests
import os
from sqlalchemy.orm import Session
from dotenv import load_dotenv
from models.address import Address

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
load_dotenv()

COORD_API_BASE: str = os.environ.get("COORD_API_BASE", "http://localhost:3000")
REQUEST_TIMEOUT: int = 10

MAX_PARK_DRIFT_METRES: float = 500.0  # ignore park GPS readings further than this
MAX_DOOR_DRIFT_METRES: float = 200.0  # ignore door GPS readings further than this


class CoordinateError(Exception):
    pass


class AddressNotFoundError(CoordinateError):
    pass


# ---------------------------------------------------------------------------
# Haversine distance
# ---------------------------------------------------------------------------

def _haversine_metres(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Approximate distance in metres between two lat/lng points."""
    R = 6_371_000
    phi1, phi2 = radians(lat1), radians(lat2)
    dphi = radians(lat2 - lat1)
    dlam = radians(lng2 - lng1)
    a = sin(dphi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(dlam / 2) ** 2
    return R * 2 * atan2(sqrt(a), sqrt(1 - a))


# ---------------------------------------------------------------------------
# Raw API call
# ---------------------------------------------------------------------------

def _fetch_from_api(door: str, postcode: str) -> tuple[float, float, str]:
    try:
        resp = requests.get(
            f"{COORD_API_BASE}/coordinates",
            params={"door": door, "postcode": postcode},
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise CoordinateError(f"Network error reaching coordinate API: {exc}") from exc

    if resp.status_code == 404:
        raise AddressNotFoundError(f"Address not found: {door} {postcode}")

    if not resp.ok:
        raise CoordinateError(
            f"Coordinate API returned {resp.status_code}: {resp.text[:200]}"
        )

    data: dict[str, object] = resp.json()

    try:
        lat      = float(data["latitude"])   # type: ignore[arg-type]
        lng      = float(data["longitude"])  # type: ignore[arg-type]
        accuracy = str(data.get("accuracy", "unknown"))
    except (KeyError, TypeError, ValueError) as exc:
        raise CoordinateError(f"Unexpected API response shape: {data}") from exc

    return lat, lng, accuracy


# ---------------------------------------------------------------------------
# Cache-aware lookup
# ---------------------------------------------------------------------------

def get_coordinates(address: Address, session: Session) -> tuple[float, float]:
    if address.door_lat is not None and address.door_lng is not None:
        return (address.door_lat, address.door_lng)

    lat, lng, _ = _fetch_from_api(address.premise, address.postcode)

    address.door_lat = lat
    address.door_lng = lng

    if address.park_lat is None or address.park_lng is None:
        address.park_lat = lat
        address.park_lng = lng

    session.add(address)
    session.commit()
    return (lat, lng)


# ---------------------------------------------------------------------------
# Update park coordinates (called on Park button)
# ---------------------------------------------------------------------------

def update_park_coordinates(
    address: Address,
    park_lat: float,
    park_lng: float,
    session: Session,
) -> None:
    """
    Update park coordinates from real driver GPS.
    Ignores readings further than MAX_PARK_DRIFT_METRES from the stored value
    to prevent bad GPS ruining accurate data.
    """
    if address.park_lat is not None and address.park_lng is not None:
        dist = _haversine_metres(address.park_lat, address.park_lng, park_lat, park_lng)
        if dist > MAX_PARK_DRIFT_METRES:
            return  # too far away — ignore

        # Rolling average with existing value
        address.park_lat = (address.park_lat + park_lat) / 2
        address.park_lng = (address.park_lng + park_lng) / 2
    else:
        address.park_lat = park_lat
        address.park_lng = park_lng

    session.add(address)
    session.commit()


# ---------------------------------------------------------------------------
# Update door coordinates (called on Picture button)
# ---------------------------------------------------------------------------

def update_door_coordinates(
    address: Address,
    door_lat: float,
    door_lng: float,
    session: Session,
) -> None:
    """
    Update door coordinates from real driver GPS taken at moment of photo.
    Ignores readings further than MAX_DOOR_DRIFT_METRES from stored value.
    """
    if address.door_lat is not None and address.door_lng is not None:
        dist = _haversine_metres(address.door_lat, address.door_lng, door_lat, door_lng)
        if dist > MAX_DOOR_DRIFT_METRES:
            return  # too far — ignore

        # Rolling average
        address.door_lat = (address.door_lat + door_lat) / 2
        address.door_lng = (address.door_lng + door_lng) / 2
    else:
        address.door_lat = door_lat
        address.door_lng = door_lng

    session.add(address)
    session.commit()


# ---------------------------------------------------------------------------
# Bulk geocode
# ---------------------------------------------------------------------------

def bulk_geocode(addresses: list[Address], session: Session) -> dict[int, str]:
    errors: dict[int, str] = {}
    for address in addresses:
        if address.door_lat is not None:
            continue
        try:
            get_coordinates(address, session)
        except (CoordinateError, AddressNotFoundError) as exc:
            errors[address.id] = str(exc)
    return errors
