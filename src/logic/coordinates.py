from __future__ import annotations

import requests
from sqlalchemy.orm import Session

from models.address import Address

# ---------------------------------------------------------------------------
# Config — set this to wherever your Node API is running
# ---------------------------------------------------------------------------

COORD_API_BASE: str = "http://localhost:3000"
REQUEST_TIMEOUT: int = 10  # seconds


class CoordinateError(Exception):
    """Raised when the coordinate API returns an error or unexpected response."""
    pass


class AddressNotFoundError(CoordinateError):
    """Raised when the API returns 404 — address could not be geocoded."""
    pass


# ---------------------------------------------------------------------------
# Raw API call
# ---------------------------------------------------------------------------

def _fetch_from_api(door: str, postcode: str) -> tuple[float, float, str]:
    """
    Call the coordinate API and return (latitude, longitude, accuracy).

    Raises:
        AddressNotFoundError: if the address isn't found (404).
        CoordinateError: on any other API or network failure.
    """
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
        lat = float(data["latitude"])  # type: ignore[arg-type]
        lng = float(data["longitude"])  # type: ignore[arg-type]
        accuracy: str = str(data.get("accuracy", "unknown"))
    except (KeyError, TypeError, ValueError) as exc:
        raise CoordinateError(f"Unexpected API response shape: {data}") from exc

    return lat, lng, accuracy


# ---------------------------------------------------------------------------
# Cache-aware lookup — the main function to call from the rest of the app
# ---------------------------------------------------------------------------

def get_coordinates(address: Address, session: Session) -> tuple[float, float]:
    """
    Return (lat, lng) for an address.

    Checks the DB cache first. If coordinates are missing, calls the API,
    stores both park and door coords (same point initially — park coords
    get updated to real GPS data once drivers complete deliveries), then
    saves to DB.

    Returns the door coordinates as the primary pair.

    Raises:
        AddressNotFoundError: if the address can't be geocoded.
        CoordinateError: on API/network failure.
    """
    # Cache hit — already have coordinates stored
    if address.door_lat is not None and address.door_lng is not None:
        return (address.door_lat, address.door_lng)

    # Cache miss — call the API
    lat, lng, accuracy = _fetch_from_api(address.premise, address.postcode)

    # Store door coordinates
    address.door_lat = lat
    address.door_lng = lng

    # Use same point for park initially if not already set.
    # Real park coords come from driver GPS on first completed delivery.
    if address.park_lat is None or address.park_lng is None:
        address.park_lat = lat
        address.park_lng = lng

    session.add(address)
    session.commit()

    return (lat, lng)


def update_park_coordinates(
    address: Address,
    park_lat: float,
    park_lng: float,
    session: Session,
) -> None:
    """
    Update the park coordinates for an address from real driver GPS data.
    Called when a driver marks a stop as parked.
    Over time this gives accurate parking spots per address.
    """
    address.park_lat = park_lat
    address.park_lng = park_lng
    session.add(address)
    session.commit()


def bulk_geocode(addresses: list[Address], session: Session) -> dict[int, str]:
    """
    Geocode a list of addresses that are missing coordinates.
    Skips any that already have coordinates cached.

    Returns a dict of {address_id: error_message} for any that failed,
    so the caller can surface warnings without aborting the whole batch.
    """
    errors: dict[int, str] = {}

    for address in addresses:
        if address.door_lat is not None:
            continue  # already cached
        try:
            get_coordinates(address, session)
        except (CoordinateError, AddressNotFoundError) as exc:
            errors[address.id] = str(exc)

    return errors
