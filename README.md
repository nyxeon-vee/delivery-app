# RouteRunner 🚚

RouteRunner is a delivery management system built for supermarkets with online delivery operations. It helps managers plan and optimise driver routes, and gives drivers a mobile-friendly app to navigate stops, capture proof of delivery, and mark orders as done.

Over time, RouteRunner learns from real deliveries — recording accurate parking spots, door locations, and time spent at each address — so future route predictions become more accurate and drivers find addresses faster.

---

## Features

**For managers (`/manage`)**
- Create delivery slots and routes for any store and date
- Add orders and assign them to routes
- Optimise routes using Google Distance Matrix (nearest-neighbour TSP)
- Drag-and-drop to manually reorder stops
- Predicted vs actual delivery scatter graph (updates live as drivers complete stops)
- Lock routes to make them available to drivers
- Print an A4 loading sheet with QR code (last-in-first-out order for van loading)

**For drivers (`/driver`)**
- Scan a QR code to access the route on their phone
- Map with parking pin (🅿) and door pin (📦) for each stop
- Navigate, park, take proof-of-delivery photo, mark as done
- Stop list and full route map views

**Self-improving data**
- Parking coordinates refined from real driver GPS (500m guard against bad readings)
- Door coordinates refined from photo GPS (200m guard)
- Average time-per-crate updated after each delivery for better future estimates

---

## Project structure

```
src/
├── app.py                      # Flask app factory, auth, logging, security headers
├── seed.py                     # Populate DB with test data
├── reset_db.py                 # Drop and reinitialise database (production reset)
├── manage_users.py             # CLI: add/change/disable users
├── lookup.py                   # CLI: look up order + proof of delivery image
├── database.py                 # SQLAlchemy engine + session (SQLite / PostgreSQL)
├── models/
│   ├── address.py              # Address with coordinate cache
│   ├── customer.py
│   ├── drive_time.py           # Cached Google drive times between coordinate pairs
│   ├── order.py                # Order + OrderLine
│   ├── product.py
│   ├── route.py                # Route + RouteStop
│   ├── store.py
│   └── user.py                 # Auth user with hashed password
├── services/
│   ├── coordinates.py          # Geocoding API wrapper + coordinate cache
│   └── optimiser.py            # Route optimisation (nearest-neighbour TSP + cheapest insert)
├── blueprints/
│   ├── auth.py                 # /login, /logout
│   ├── manage.py               # /manage — route planning
│   └── driver.py               # /driver — driver app
├── templates/
│   ├── auth/
│   │   └── login.html
│   ├── manage/
│   │   ├── index.html          # Store + date picker
│   │   ├── day.html            # Day overview: slots + unassigned orders
│   │   ├── slot_overview.html  # Slot detail: scatter graph, route columns, map
│   │   └── print.html          # A4 print sheet with QR code
│   └── driver/
│       ├── index.html          # Driver home / QR scan landing
│       ├── current_stop.html   # Current stop: map, crates, park/photo/done
│       ├── stop_list.html      # All stops read-only list
│       └── map.html            # Full route map with tap-to-view pin cards
└── static/
    ├── css/
    │   ├── style.css           # Base dark theme
    │   ├── manage.css          # Management UI
    │   └── driver.css          # Driver app
    └── js/
        ├── manage_day.js       # Day view: modals, add slot/order, assign
        ├── manage_slot.js      # Slot view: scatter graph, maps, drag-drop
        ├── driver_stop.js      # Current stop: park, photo, mark done
        └── driver_map.js       # Driver map: pins, location, pop-up cards
```

---

## Installation

### 1. Python dependencies

```bash
# Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Linux / macOS
venv\Scripts\activate           # Windows

# Install dependencies
pip install -r requirements.txt
```

### 2. Coordinates API

RouteRunner uses a separate Node.js server to geocode addresses via Google Maps.

```bash
# In the coordinates API directory
npm install
node index.js
```

The server runs on `http://localhost:3000` by default. Make sure it is running before starting RouteRunner.

### 3. PostgreSQL

**Ubuntu / Debian**
```bash
sudo apt install postgresql
sudo systemctl enable --now postgresql
```

**Arch Linux**
```bash
sudo pacman -S postgresql
sudo -u postgres initdb -D /var/lib/postgres/data
sudo systemctl enable --now postgresql
```

**macOS (Homebrew)**
```bash
brew install postgresql
brew services start postgresql
```

**Create the database and user**
```bash
sudo -u postgres psql
```
```sql
CREATE USER routerunner WITH PASSWORD 'yourpassword';
CREATE DATABASE routerunner OWNER routerunner;
\q
```

### 4. Environment variables

Copy `.env.example` to `.env` and fill in the values:

```bash
cp .env.example .env
```

| Variable | Description |
|----------|-------------|
| `SECRET_KEY` | Long random string for Flask session signing. Generate with: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `DATABASE_URL` | PostgreSQL: `postgresql://routerunner:password@localhost/routerunner` or SQLite: `sqlite:///delivery.db` |
| `GOOGLE_API_KEY` | Google Maps API key. Must have **Geocoding API** and **Distance Matrix API** enabled in Google Cloud Console |
| `DEFAULT_USERNAME` | Username for the admin account created on first run (default: `admin`) |
| `DEFAULT_PASSWORD` | Password for the admin account — **change immediately after first login** |

### 5. Initialise the database

```bash
cd src
python reset_db.py
```

This drops any existing tables, recreates the schema cleanly, seeds the store, and creates the default admin user.

### 6. Run the server

**Development**
```bash
python app.py
```

**Production (Gunicorn + nginx)**
```bash
gunicorn -w 4 -b 127.0.0.1:5000 --timeout 120 "app:create_app()"
```

For a permanent service, create `/etc/systemd/system/routerunner.service`:

```ini
[Unit]
Description=RouteRunner
After=network.target

[Service]
User=youruser
WorkingDirectory=/path/to/delivery-app/src
EnvironmentFile=/path/to/delivery-app/src/.env
ExecStart=/path/to/venv/bin/gunicorn -w 4 -b 127.0.0.1:5000 --timeout 120 "app:create_app()"
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now routerunner
```

### 7. HTTPS

GPS on mobile browsers requires HTTPS. Use nginx as a reverse proxy with a Let's Encrypt certificate:

```bash
sudo certbot --nginx -d yourdomain.com
```

Nginx config (proxy to Gunicorn):

```nginx
server {
    listen 443 ssl;
    server_name yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## Usage

### Authentication

All routes require login. On first run, an admin account is created using `DEFAULT_USERNAME` and `DEFAULT_PASSWORD` from `.env`.

To manage users:

```bash
python manage_users.py list
python manage_users.py add <username> <password>
python manage_users.py password <username> <new_password>
python manage_users.py disable <username>
```

---

### `/manage` — Store and date picker

Select a store and date to begin planning.

---

### `/manage/<store>/<date>` — Day overview

Shows all delivery slots for the selected day as horizontal route bars, and a pool of unassigned orders on the right.

**What you can do here:**
- **Add a slot** — define a time window (e.g. 08:00–10:00). The first route is created automatically.
- **Add an order** — enter customer name, address, phone number and crate breakdown. The address is geocoded automatically via Google Maps.
- **Assign an order to a route** — select a slot and route from the dropdown on each unassigned order card, then click Assign. The stop is inserted at the cheapest position using cached drive times (no API call).
- **Add another route to a slot** — click the `+ Route` button next to the slot.
- **Optimise or lock** a route directly from the day view using the ⚡ and 🔒 buttons on each route bar.

---

### `/manage/<store>/<date>/<slot>` — Slot detail

One column per route. This is where you fine-tune routes before locking them.

**Each route column shows:**

- **Scatter graph** — X axis is time, Y axis is stop number. Grey dots are predicted arrival times (slot start + 20 min loading + drive times + dwell times). Green dots are actual arrival times recorded by the driver. A red shaded zone marks the loading period. Blue diamonds mark depot depart and return.
- **Timeline circles** — numbered stop sequence with connecting lines.
- **Stop list** — full details per stop including address, customer, crates and predicted arrival time. Drag and drop to reorder stops manually.
- **Route map** — Leaflet map showing all stop positions.

**Actions:**
- ⚡ **Optimise** — reorders stops for minimum total drive time using Google Distance Matrix (nearest-neighbour TSP). Stops that cannot fit within the 2-hour window are flagged ⚠ and automatically moved to another route or a new one.
- 🔒 **Lock** — finalises the route. Locked routes are read-only and immediately available to drivers via QR code. Cannot lock if flagged stops remain.
- **Print** — generates an A4 sheet with the route QR code and a loading table in reverse delivery order (last-in-first-out for van loading).

---

### `/driver` — Driver app

Drivers scan the QR code from the printed sheet or navigate to the URL directly.

**Stop flow:**
1. **Start route** — confirms departure from depot
2. **Navigate** → opens Google Maps directions to the parking spot
3. **Park** — records GPS coordinates and timestamp
4. **Take photo** — captures proof of delivery, records GPS at door
5. **Mark as delivered** — completes the stop, updates rolling averages
6. **End route** — confirms return to depot

**Other views:**
- `/list` — read-only list of all stops with crate breakdown
- `/map` — full route map; tap any pin to view stop details and navigate

---

## CLI tools

**Look up a proof of delivery:**
```bash
python lookup.py 420XX06062026XX01
```
Prints order details and saves the proof-of-delivery photo as `pod_<ref>.jpg`.

**Reset the database:**
```bash
python reset_db.py
```

**Populate with test data:**
```bash
python seed.py
```

---

## Key design decisions

**Coordinate cache** — `Address` stores `park_lat/lng` and `door_lat/lng`. The geocoding API is called once per address. Park coordinates are refined from real driver GPS after each delivery (ignored if more than 500m away). Door coordinates are refined from photo GPS (ignored if more than 200m away).

**Drive time cache** — `DriveTime` table stores Google Distance Matrix results by coordinate pair. Once cached, a pair is never re-fetched. Delete the row to force a refresh.

**Cheapest-insertion heuristic** — when adding a stop manually, RouteRunner finds the gap in the existing route where the detour is smallest, using cached drive times or straight-line distance as fallback. No API call required.

**Depot orders** — each route has a separate `DEPOT-START` and `DEPOT-END` order so depot departure and return are tracked independently per route.

**Timestamps** — stored as UTC in the database, converted to `Europe/London` (handles GMT/BST automatically) for display.

**Predicted times** — include 20-minute loading time + drive time from depot to first stop + drive times between stops (from cache) + dwell time per stop (crates × average seconds per crate for that address).

---

## API routes

| Method | Path | Description |
|--------|------|-------------|
| GET | `/login` | Login page |
| GET | `/logout` | Log out |
| GET | `/manage/` | Store + date picker |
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
| GET | `/driver/` | Driver home / QR scan |
| GET | `/driver/<qr_key>` | Current stop |
| GET | `/driver/<qr_key>/list` | Stop list |
| GET | `/driver/<qr_key>/map` | Route map |
| GET | `/driver/<qr_key>/current-stop/products` | Order product list |
| POST | `/driver/<qr_key>/current-stop/park` | Record park GPS |
| POST | `/driver/<qr_key>/current-stop/picture` | Record photo GPS |
| POST | `/driver/<qr_key>/current-stop/mark-done` | Complete stop |

---

## Requirements

- Python 3.11+
- PostgreSQL 14+ (or SQLite for development)
- Node.js (for the coordinates API server)
- Google Maps API key with Geocoding API and Distance Matrix API enabled
- nginx + Let's Encrypt for production HTTPS
