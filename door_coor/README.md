# UK Address Coordinates API

A lightweight Node.js/Express API that returns GPS coordinates for a UK address given a **postcode** and **door number**.

## Quick Start

```bash
npm install
node server.js
```

Server runs on `http://localhost:3000`.

---

## Endpoints

### `GET /coordinates`

Returns coordinates for a specific door + postcode.

| Param | Required | Description |
|-------|----------|-------------|
| `postcode` | ✅ | UK postcode (e.g. `EH21 6AA`) |
| `door` | ✅ | House/flat number (e.g. `42`) |
| `osApiKey` | ❌ | OS Places API key for door-level precision |

**Example:**
```
GET /coordinates?postcode=EH21 6AA&door=42
```

**Response (postcode centroid — free, no key):**
```json
{
  "postcode": "EH216AA",
  "door": "42",
  "latitude": 55.9456,
  "longitude": -3.0523,
  "accuracy": "postcode_centroid",
  "address": "42, EH21 6AA, East Lothian",
  "source": "postcodes.io",
  "note": "Postcode centroid — provide an OS Places API key for door-level accuracy"
}
```

**Response (door-level — with OS Places key):**
```json
{
  "postcode": "EH216AA",
  "door": "42",
  "latitude": 55.94561,
  "longitude": -3.05234,
  "accuracy": "door_level",
  "address": "42 HIGH STREET, MUSSELBURGH",
  "source": "OS Places API"
}
```

---

### `GET /postcode/:postcode`

Returns raw postcode metadata (no door number needed).

```
GET /postcode/EH21 6AA
```

---

### `GET /health`

Health check endpoint.

---

## Accuracy Levels

| Mode | Accuracy | Cost | How |
|------|----------|------|-----|
| **Postcode centroid** | ~50–200m | Free | postcodes.io (no key) |
| **Door level** | ~1–5m | Free tier available | OS Places API key required |

### Getting an OS Places API key (free tier)
1. Register at https://osdatahub.os.uk/
2. Create a project and add the **OS Places API**
3. Free tier: 1,000 transactions/month

---

## Error Responses

| Code | Meaning |
|------|---------|
| `400` | Missing/invalid params |
| `404` | Postcode not found |
| `500` | Upstream API error |


### To do
1. Swap os places for google maps api

