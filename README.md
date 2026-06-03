# RouteRunner 🚚

A Flask delivery management system for planning routes and tracking drivers in real time.

## Project structure

```
src/
├── app.py                      # Flask app factory, template filters
├── seed.py                     # Populate DB with test data
├── lookup.py                   # CLI tool: look up order + proof of delivery
├── database.py                 # SQLAlchemy engine + session
├── models/
│   ├── address.py              # Address (with coordinate cache)
│   ├── customer.py
│   ├── drive_time.py           # Cached Google drive times between coord pairs
│   ├── order.py                # Order + OrderLine
│   ├── product.py
│   ├── route.py                # Route + RouteStop
│   └── store.py
├── services/
│   ├── coordinates.py          # Geocoding API wrapper + coordinate cache
│   └── optimiser.py            # Route optimisation (nearest-neighbour TSP)
├── blueprints/
│   ├── manage.py               # /manage — route planning
│   └── driver.py               # /driver — driver app
├── templates/
│   ├── manage/
│   │   ├── index.html          # Store + date picker
│   │   ├── day.html            # Day overview: all slots + unassigned orders
│   │   ├── slot_overview.html  # Slot detail: route columns, scatter graph, map
│   │   └── print.html          # Print sheet with QR code (A4, black ink)
│   └── driver/
│       ├── index.html          # Driver home / QR scan landing
│       ├── current_stop.html   # Current stop (map, crates, park/photo/done)
│       ├── stop_list.html      # All stops list (read-only)
│       └── map.html            # Full route map with pin cards
└── static/
    ├── css/
    │   ├── style.css           # Base theme (dark, RouteRunner branding)
    │   ├── manage.css          # Management UI styles
    │   └── driver.css          # Driver app styles
    └── js/
        ├── manage_day.js       # Day view: modals, add slot/order, assign
        ├── manage_slot.js      # Slot view: scatter graph, maps, drag-drop
        ├── driver_stop.js      # Current stop: park, photo, mark done
        └── driver_map.js       # Driver map: pins, location, pop-up cards
```

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Copy and fill in environment variables
cp .env.example .env   # set GOOGLE_API_KEY

# Run
python src/app.py
```

## HTTPS (required for GPS on local network)

```bash
openssl req -x509 -newkey rsa:4096 -keyout key.pem -out cert.pem -days 365 -nodes \
  -subj "/CN=YOUR_LOCAL_IP"
```

Then in `app.py`:
```python
create_app().run(host="0.0.0.0", port=5000, ssl_context=("cert.pem", "key.pem"))
```

## Seed test data

```bash
python src/seed.py
```

Wipes and recreates: 1 store, 3 customers, 3 products, 3 orders, 1 locked route for today.
Prints the driver URL and QR key at the end.

## Look up a proof of delivery

```bash
python src/lookup.py 420XX03062026XX01
```

Prints order details and saves the proof-of-delivery photo as `pod_<ref>.jpg`.

## Management flow

```
/manage                          → pick store + date
/manage/420/03-06-2026           → day view: slots as bars, unassigned orders pool
/manage/420/03-06-2026/0800-1000 → slot detail: one column per route
```

**In slot detail:**
- Scatter graph: grey dots = predicted arrivals, green dots = actual (from driver GPS)
- Timeline circles: numbered stops with connecting lines
- Stop list: drag-and-drop to rearrange (locked routes are read-only)
- ⚡ Optimise: full nearest-neighbour TSP (calls Google Distance Matrix API)
- 🔒 Lock: finalises route and makes it available to drivers
- Print: A4 sheet with QR code, loading order table (LIFO), driver signature fields

**Adding a stop:**
Uses cheapest-insertion heuristic — no API calls, instant. Finds the gap in the route where inserting the new stop adds the least extra drive time, using cached drive times or straight-line distance as fallback.

## Driver app flow

```
/driver                          → home / QR scan
/driver/<qr_key>                 → current stop (depot start → deliveries → depot end)
/driver/<qr_key>/list            → all stops (read-only)
/driver/<qr_key>/map             → full map, tap pins for stop details
```

**Stop flow:** Navigate → Park (records GPS) → Photo (records GPS, updates door coords) → Mark done (records time, updates rolling averages)

## Key design decisions

**Coordinate cache** — `Address` stores `park_lat/lng` and `door_lat/lng`. Geocoding API only called once per address. Park coords updated from real driver GPS each delivery (500m guard). Door coords updated from photo GPS (200m guard).

**Drive time cache** — `DriveTime` table stores Google Distance Matrix results by coord pair. Pairs cached forever; delete the row to force a refresh.

**Depot orders** — Each route has a separate `DEPOT-START` and `DEPOT-END` order so start/end states are tracked independently per route.

**Timestamps** — Stored as UTC in SQLite. Converted to `Europe/London` (BST/GMT) for display using `ZoneInfo`.

**Scatter graph predicted times** — Include drive time between stops (from cache) + 20-minute loading time. Falls back to dwell-only if matrix unavailable.

## API routes

| Method | Path | Description |
|--------|------|-------------|
| GET | `/manage/` | Store picker |
| GET | `/manage/<store>/<date>` | Day overview |
| GET | `/manage/<store>/<date>/<slot>` | Slot detail |
| POST | `/manage/<store>/<date>/<slot>/add_route` | Create route |
| POST | `/manage/<store>/<date>/add_order` | Create order |
| POST | `/manage/<store>/<date>/<slot>/<idx>/add_stop` | Add stop (cheapest-insert) |
| DELETE | `/manage/<store>/<date>/<slot>/<idx>/remove_stop/<pos>` | Remove stop |
| POST | `/manage/<store>/<date>/<slot>/<idx>/rearrange` | Drag-drop reorder |
| POST | `/manage/<store>/<date>/<slot>/<idx>/optimise` | Full TSP optimise |
| POST | `/manage/<store>/<date>/<slot>/<idx>/lock` | Lock route |
| GET | `/manage/<store>/<date>/<slot>/<idx>/print` | Print sheet |
| GET | `/driver/` | Driver home |
| GET | `/driver/<qr_key>` | Current stop |
| GET | `/driver/<qr_key>/list` | Stop list |
| GET | `/driver/<qr_key>/map` | Route map |
| GET | `/driver/<qr_key>/current-stop/products` | Order products |
| POST | `/driver/<qr_key>/current-stop/park` | Record park GPS |
| POST | `/driver/<qr_key>/current-stop/picture` | Record photo GPS |
| POST | `/driver/<qr_key>/current-stop/mark-done` | Complete stop |

## Environment variables

```
GOOGLE_API_KEY=AIza...    # Used for Geocoding + Distance Matrix APIs
```

Both APIs must be enabled on the same key in Google Cloud Console.

## Requirements

- Python 3.11+
- See `requirements.txt` for packages
- Node.js (for the separate coordinates API server)
- Google Maps API key with Geocoding + Distance Matrix enabled
