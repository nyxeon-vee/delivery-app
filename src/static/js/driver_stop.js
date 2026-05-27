"use strict";

// ── Depot done (start/end route) ──────────────────────────────────────────

async function markDepotDone() {
  const resp = await fetch(`/driver/${QR_KEY}/current-stop/mark-done`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  const data = await resp.json();
  if (data.ok) window.location.reload();
}
window.markDepotDone = markDepotDone;

// ── Map ────────────────────────────────────────────────────────────────────

if (HAS_STOP) {
  const map = L.map("stop-map", { zoomControl: false });

  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap contributors", maxZoom: 19,
  }).addTo(map);

  // Parking pin — blue P
  const parkIcon = L.divIcon({
    className: "",
    html: `<div class="map-pin" style="background:#64b4ff;">
             <div class="map-pin-inner">🅿</div>
           </div>`,
    iconSize: [36, 36], iconAnchor: [18, 36],
  });

  // Door pin — yellow parcel
  const doorIcon = L.divIcon({
    className: "",
    html: `<div class="map-pin" style="background:#f5c518;">
             <div class="map-pin-inner">📦</div>
           </div>`,
    iconSize: [36, 36], iconAnchor: [18, 36],
  });

  if (STOP_TYPE === "start" || STOP_TYPE === "end") {
    // Depot — just one pin
    L.marker([PARK_LAT, PARK_LNG], { icon: parkIcon })
      .addTo(map).bindPopup(STOP_TYPE === "start" ? "Depot — load van" : "Depot — return here");
    map.setView([PARK_LAT, PARK_LNG], 16);
  } else {
    L.marker([PARK_LAT, PARK_LNG], { icon: parkIcon })
      .addTo(map).bindPopup("Park here");
    L.marker([DOOR_LAT, DOOR_LNG], { icon: doorIcon })
      .addTo(map).bindPopup("Deliver here");
    const bounds = L.latLngBounds([[PARK_LAT, PARK_LNG], [DOOR_LAT, DOOR_LNG]]);
    map.fitBounds(bounds, { padding: [40, 40], maxZoom: 17 });
  }

  // Driver location
  if (navigator.geolocation) {
    const driverIcon = L.divIcon({
      className: "",
      html: `<div style="
        width:14px;height:14px;border-radius:50%;
        background:#3ddc84;border:2px solid #fff;
        box-shadow:0 0 0 4px rgba(61,220,132,0.3);">
      </div>`,
      iconSize: [14, 14], iconAnchor: [7, 7],
    });

    /** @type {L.Marker | null} */
    let driverMarker = null;

    navigator.geolocation.watchPosition((pos) => {
      const { latitude, longitude } = pos.coords;
      if (!driverMarker) {
        driverMarker = L.marker([latitude, longitude], { icon: driverIcon })
          .addTo(map).bindPopup("You");
      } else {
        driverMarker.setLatLng([latitude, longitude]);
      }
    }, null, { enableHighAccuracy: true });
  }
}

// ── Park ───────────────────────────────────────────────────────────────────

let parked = false;

function handlePark() {
  if (!navigator.geolocation) {
    sendPark(PARK_LAT, PARK_LNG);
    return;
  }
  navigator.geolocation.getCurrentPosition(
    (pos) => sendPark(pos.coords.latitude, pos.coords.longitude),
    ()    => sendPark(PARK_LAT, PARK_LNG),
    { enableHighAccuracy: true, timeout: 8000 },
  );
}

async function sendPark(lat, lng) {
  const btn = document.getElementById("park-btn");
  btn.disabled = true;
  btn.textContent = "Parking…";

  await fetch(`/driver/${QR_KEY}/current-stop/park`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lat, lng }),
  });

  parked = true;
  document.getElementById("action-buttons").classList.add("hidden");
  document.getElementById("post-park").classList.remove("hidden");
}

// ── Photo ──────────────────────────────────────────────────────────────────

/** @type {string | null} */
let photoData = null;

/** @param {HTMLInputElement} input */
function photoSelected(input) {
  const file = input.files?.[0];
  if (!file) return;

  const reader = new FileReader();
  reader.onload = (e) => {
    photoData = /** @type {string} */ (e.target?.result ?? null);
    const preview = document.getElementById("photo-preview");
    preview.innerHTML = `<img src="${photoData}" alt="Proof of delivery"/>`;
    preview.classList.remove("hidden");

    // Record picture GPS
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => fetch(`/driver/${QR_KEY}/current-stop/picture`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
        }),
        () => {},
        { enableHighAccuracy: true, timeout: 8000 },
      );
    }

    document.getElementById("done-btn").disabled = false;
  };
  reader.readAsDataURL(file);
}

// ── Mark done ──────────────────────────────────────────────────────────────

async function markDone() {
  const btn = document.getElementById("done-btn");
  btn.disabled = true;
  btn.textContent = "Saving…";

  const resp = await fetch(`/driver/${QR_KEY}/current-stop/mark-done`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ proof: photoData }),
  });

  const data = await resp.json();
  if (data.ok) {
    // Reload page to show next stop
    window.location.reload();
  } else {
    btn.disabled = false;
    btn.textContent = "✓ Mark as delivered";
    alert("Error: " + (data.error || "Unknown error"));
  }
}

// ── Products ───────────────────────────────────────────────────────────────

let productsLoaded = false;

async function loadProducts() {
  const list = document.getElementById("products-list");
  const btn  = document.getElementById("products-btn");

  if (productsLoaded) {
    list.classList.toggle("hidden");
    btn.textContent = list.classList.contains("hidden")
      ? "View order contents" : "Hide order contents";
    return;
  }

  btn.textContent = "Loading…";

  const resp = await fetch(`/driver/${QR_KEY}/current-stop/products`);
  const data = await resp.json();

  list.innerHTML = (data.products || [])
    .map(p => `
      <div class="product-row">
        <span>${p.name}</span>
        <span class="product-qty">× ${p.quantity}</span>
      </div>
    `)
    .join("") || '<div class="product-row">No products listed.</div>';

  productsLoaded = true;
  list.classList.remove("hidden");
  btn.textContent = "Hide order contents";
}

window.handlePark    = handlePark;
window.photoSelected = photoSelected;
window.markDone      = markDone;
window.loadProducts  = loadProducts;
