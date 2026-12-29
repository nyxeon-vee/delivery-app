const express = require("express");
const cors = require("cors");
const axios = require("axios");

const app = express();
const PORT = process.env.PORT || 3000;
const DOOR_API_KEY = process.env.DOOR_API_KEY || "key";
app.use(cors());
app.use(express.json());

const GOOGLE_GEOCODE_BASE = "https://maps.googleapis.com/maps/api/geocode/json";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function normalisePostcode(raw) {
  const stripped = raw.replace(/\s+/g, "").toUpperCase();
  return stripped.slice(0, -3) + " " + stripped.slice(-3);
}

function isValidUKPostcode(postcode) {
  const re = /^[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}$/;
  return re.test(postcode.toUpperCase().replace(/\s+/g, " ").trim());
}

/**
 * Query Google Geocoding API with a full address string.
 * Returns coordinates, formatted address, and match accuracy type.
 */
async function googleGeocode(address, apiKey) {
  const { data } = await axios.get(GOOGLE_GEOCODE_BASE, {
    params: {
      address,
      key:        apiKey,
      region:     "gb",   // bias results toward Great Britain
      components: "country:GB",
    },
  });

  if (data.status === "REQUEST_DENIED") {
    const err = new Error(data.error_message || "Request denied");
    err.code = 401;
    throw err;
  }

  if (data.status === "ZERO_RESULTS" || !data.results?.length) return null;

  const result = data.results[0];
  const { lat, lng } = result.geometry.location;

  // Extract useful address components
  const components = result.address_components || [];
  const get = (type) =>
    components.find((c) => c.types.includes(type))?.long_name || null;

  return {
    latitude:         parseFloat(lat.toFixed(6)),
    longitude:        parseFloat(lng.toFixed(6)),
    formattedAddress: result.formatted_address,
    locationType:     result.geometry.location_type, // ROOFTOP, RANGE_INTERPOLATED, GEOMETRIC_CENTER, APPROXIMATE
    matchTypes:       result.types,
    streetNumber:     get("street_number"),
    route:            get("route"),
    locality:         get("postal_town") || get("locality"),
    county:           get("administrative_area_level_2"),
    country:          get("country"),
    postcode:         get("postal_code"),
  };
}

function accuracyLabel(locationType) {
  switch (locationType) {
    case "ROOFTOP":             return "door_level";
    case "RANGE_INTERPOLATED":  return "street_interpolated";
    case "GEOMETRIC_CENTER":    return "street_or_postcode_centroid";
    default:                    return "approximate";
  }
}

function handleGoogleError(err, res) {
  if (err.code === 401)
    return res.status(401).json({ error: "Invalid or unauthorised Google API key", detail: err.message });
  console.error(err.message);
  return res.status(500).json({ error: "Geocoding lookup failed", detail: err.message });
}

// ---------------------------------------------------------------------------
// Shared handler for GET /coordinates and POST /coordinates
// ---------------------------------------------------------------------------

async function coordinatesHandler(req, res) {
  const { postcode, door, key } = req.method === "POST" ? req.body : req.query;

  if (!postcode) return res.status(400).json({ error: "Missing required param: postcode" });
  if (!door)     return res.status(400).json({ error: "Missing required param: door" });
  //if (!key)      return res.status(400).json({ error: "Missing required param: key (your Google Geocoding API key)" });

  const normPostcode = normalisePostcode(postcode);
  if (!isValidUKPostcode(normPostcode))
    return res.status(400).json({ error: "Invalid UK postcode format" });

  // Build the address query: "42 EH21 6AA, UK"
  // Google resolves this well — door + postcode is enough for most UK addresses
  const query = `${door} ${normPostcode}, UK`;

  try {
    const result = await googleGeocode(query, DOOR_API_KEY);

    if (!result) {
      return res.status(404).json({ error: "Address not found", query });
    }

    return res.json({
      postcode:         normPostcode,
      door,
      latitude:         result.latitude,
      longitude:        result.longitude,
      accuracy:         accuracyLabel(result.locationType),
      locationType:     result.locationType,
      formattedAddress: result.formattedAddress,
      locality:         result.locality,
      county:           result.county,
      country:          result.country,
      source:           "Google Geocoding API",
    });
  } catch (err) {
    return handleGoogleError(err, res);
  }
}

// ---------------------------------------------------------------------------
// Routes
// ---------------------------------------------------------------------------

// GET /coordinates?postcode=EH21 6AA&door=42&key=YOUR_GOOGLE_KEY
app.get("/coordinates", coordinatesHandler);

// POST /coordinates  { postcode, door, key }
app.post("/coordinates", coordinatesHandler);

// GET /postcode/:postcode?key=YOUR_GOOGLE_KEY
// Postcode-only lookup — no door number needed
app.get("/postcode/:postcode", async (req, res) => {
  const { key } = req.query;
  if (!key) return res.status(400).json({ error: "Missing required param: key (your Google Geocoding API key)" });

  const normPostcode = normalisePostcode(req.params.postcode);
  if (!isValidUKPostcode(normPostcode))
    return res.status(400).json({ error: "Invalid UK postcode format" });

  try {
    const result = await googleGeocode(`${normPostcode}, UK`, key);
    if (!result) return res.status(404).json({ error: "Postcode not found" });

    return res.json({
      postcode:         normPostcode,
      latitude:         result.latitude,
      longitude:        result.longitude,
      accuracy:         accuracyLabel(result.locationType),
      formattedAddress: result.formattedAddress,
      locality:         result.locality,
      county:           result.county,
      country:          result.country,
      source:           "Google Geocoding API",
    });
  } catch (err) {
    return handleGoogleError(err, res);
  }
});

// GET /health
app.get("/health", (_req, res) => res.json({ status: "ok" }));

app.listen(PORT, () => console.log(`UK Address API running on http://localhost:${PORT}`));