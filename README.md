# RouteRunner 🚚

A Flask app for delivery drivers to plan routes and mark stops as done.

## Project structure

```
delivery_app/
├── app.py                  # Flask backend (fully statically typed)
├── mypy.ini                # mypy strict config
├── requirements.txt
├── templates/
│   ├── index.html          # Add stops / build route
│   └── route.html          # Live route view with map
└── static/
    ├── css/style.css
    └── js/
        ├── main.js         # Index page logic
        └── route.js        # Map + sidebar logic
```

## Setup

```bash
pip install -r requirements.txt
```

## Run

```bash
python app.py
```

Then open http://127.0.0.1:5000

## Type checking

```bash
python -m mypy app.py
```

## Before using

In `app.py`, replace this line with your real API URL:

```python
COORD_API_BASE: str = "https://your-coord-api.com/lookup"
```

Your API must accept `?door=42&postcode=G1+1AA` and return:

```json
{ "lat": 55.8642, "lng": -4.2518 }
```

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Planner page |
| GET | `/route` | Live route map |
| POST | `/add_stop` | Add a stop `{"door": "42", "postcode": "G1 1AA"}` |
| POST | `/mark_done/<index>` | Mark stop done |
| DELETE | `/remove_stop/<index>` | Remove a stop |
| GET | `/deliveries` | Get all deliveries as JSON |

## Next steps
- Make it so you can hide the list of deliveries ✅
- Add crate count to the delivery 
- Swap `DELIVERIES` list for SQLite (use the `sqlite3` stdlib module) add orders and adresses tables that relate to each other
- Press the pin to get delivery info
- Swap the Door + Postcode query to user and add full adress section and name for the customer, crate count, etc ✅
- Add driver login with `flask-login`
- Add time slots for the routes
- Auto-sort stops into optimal route order (nearest-neighbour or Google Maps API)
