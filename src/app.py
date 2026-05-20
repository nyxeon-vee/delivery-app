from __future__ import annotations

from flask import Flask, render_template, request, jsonify, Response
import requests as http_client

app: Flask = Flask(__name__)

# ---------------------------------------------------------------------------
# In-memory store – swap for SQLite/Postgres when you're ready
# ---------------------------------------------------------------------------

Delivery = dict[str, object]  # alias for a single delivery record
DELIVERIES: list[Delivery] = []
OS_MAP_KEY: str = "W3bDIM4t4vZmkQAcVGl0JVnQTI6n9d3F"
COORD_API_BASE: str = "http://localhost:3000/coordinates"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def fetch_coordinates(door: str, postcode: str) -> tuple[float, float]:
    """Call the external coordinate API and return (lat, lng).

    Raises ValueError if the API call fails or returns unexpected data.
    """
    resp: http_client.Response = http_client.get(
        COORD_API_BASE,
        params={"door": door, "postcode": postcode, "key": OS_MAP_KEY},
        timeout=10,
    )
    resp.raise_for_status()
    data: dict[str, float] = resp.json()

    lat: float = float(data["latitude"])
    lng: float = float(data["longitude"])
    return lat, lng


def make_delivery(door: str, postcode: str, lat: float, lng: float) -> Delivery:
    """Construct a new delivery record."""
    return {
        "door": door,
        "postcode": postcode,
        "lat": lat,
        "lng": lng,
        "done": False,
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index() -> str:
    return render_template("index.html")


@app.route("/route")
def route_view() -> str:
    return render_template("route.html", deliveries=DELIVERIES)

@app.route("/debug")
def debug() -> str:
    return str(DELIVERIES)

@app.route("/add_stop", methods=["POST"])
def add_stop() -> tuple[Response, int]:
    body: dict[str, str] | None = request.get_json(silent=True)

    if not body:
        return jsonify({"error": "JSON body required"}), 400

    door: str | None = body.get("door")
    postcode: str | None = body.get("postcode")

    if not door or not postcode:
        return jsonify({"error": "door and postcode are required"}), 400

    try:
        lat, lng = fetch_coordinates(door, postcode)
    except (http_client.RequestException, KeyError, ValueError) as exc:
        return jsonify({"error": f"Coordinate lookup failed: {exc}"}), 502

    delivery: Delivery = make_delivery(door, postcode, lat, lng)
    DELIVERIES.append(delivery)

    return jsonify({"ok": True, "deliveries": DELIVERIES}), 201


@app.route("/mark_done/<int:index>", methods=["POST"])
def mark_done(index: int) -> tuple[Response, int]:
    if index < 0 or index >= len(DELIVERIES):
        return jsonify({"error": "Stop index out of range"}), 404

    DELIVERIES[index]["done"] = True
    return jsonify({"ok": True, "deliveries": DELIVERIES}), 200


@app.route("/remove_stop/<int:index>", methods=["DELETE"])
def remove_stop(index: int) -> tuple[Response, int]:
    if index < 0 or index >= len(DELIVERIES):
        return jsonify({"error": "Stop index out of range"}), 404

    DELIVERIES.pop(index)
    return jsonify({"ok": True, "deliveries": DELIVERIES}), 200


@app.route("/deliveries")
def get_deliveries() -> Response:
    return jsonify(DELIVERIES)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app.run(host="192.168.1.195", port=5000)
