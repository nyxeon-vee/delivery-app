"use strict";

const map = L.map("full-map").setView([55.8642, -4.2518], 13);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution: "© OpenStreetMap contributors", maxZoom: 19,
}).addTo(map);

// ── Icons ──────────────────────────────────────────────────────────────────

/** @param {number} num @param {boolean} done */
function makeStopIcon(num, done, is_depot) {
  return L.divIcon({
    className: "",
    html: `<div style="
      background:${is_depot ? "#64b4ff" : "#f5c518"};
      color:#000; width:32px; height:32px; border-radius:50%;
      display:flex; align-items:center; justify-content:center;
      font-family:'Barlow',sans-serif; font-weight:900; font-size:13px;
      border: 2px solid #000; box-shadow:0 2px 6px rgba(0,0,0,0.5);
      opacity:${done ? 0 : 1};
    ">${num}</div>`,
    iconSize: [32, 32],
    iconAnchor: [16, 16],
  });
}

// Driver location dot
const driverIcon = L.divIcon({
  className: "",
  html: `<div style="width:14px;height:14px;border-radius:50%;
    background:#3ddc84;border:2px solid #fff;
    box-shadow:0 0 0 4px rgba(61,220,132,0.3);"></div>`,
  iconSize: [14, 14], iconAnchor: [7, 7],
});

// ── Place markers ──────────────────────────────────────────────────────────

/** @type {L.Marker[]} */
const markers = [];

STOPS.forEach((stop) => {
  if (!stop.park_lat || !stop.park_lng) return;

  const marker = L.marker([stop.park_lat, stop.park_lng], {
    icon: makeStopIcon(stop.position, stop.done, stop.is_depot),
  }).addTo(map);

  marker.on("click", () => openPinCard(stop));
  markers.push(marker);
});

// Fit map to all stops
if (STOPS.length > 0) {
  const bounds = L.latLngBounds(
    STOPS.filter(s => s.park_lat).map(s => [s.park_lat, s.park_lng])
  );
  map.fitBounds(bounds, { padding: [40, 60] });
}

// Driver location
if (navigator.geolocation) {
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

// ── Pin card ───────────────────────────────────────────────────────────────

/** @param {typeof STOPS[0]} stop */
function openPinCard(stop) {
  document.getElementById("pc-num").textContent     = String(stop.position);
  document.getElementById("pc-address").textContent = `${stop.premise} ${stop.street}`;
  document.getElementById("pc-postcode").textContent = stop.postcode;
  document.getElementById("pc-ref").textContent     = `# ${stop.order_ref}`;

  const cratesEl = document.getElementById("pc-crates");
  cratesEl.innerHTML = [
    stop.crates_grocery ? `<span class="crate-pill grocery">🍎 ${stop.crates_grocery}</span>` : "",
    stop.crates_chilled ? `<span class="crate-pill chilled">🧀 ${stop.crates_chilled}</span>` : "",
    stop.crates_frozen  ? `<span class="crate-pill frozen">❄️ ${stop.crates_frozen}</span>`  : "",
    `<span class="crate-pill total">T ${stop.total_crates}</span>`,
  ].join("");

  const notesEl = document.getElementById("pc-notes");
  if (stop.notes) {
    notesEl.innerHTML = `<span class="notes-icon">⚠</span> ${stop.notes}`;
    notesEl.classList.remove("hidden");
  } else {
    notesEl.classList.add("hidden");
  }

  const navLink = document.getElementById("pc-nav");
  navLink.href = `https://www.google.com/maps/dir/?api=1&destination=${stop.park_lat},${stop.park_lng}`;

  document.getElementById("pin-card").classList.remove("hidden");

  // Pan map to pin with offset for card
  map.setView([stop.park_lat, stop.park_lng], 16, { animate: true });
}

function closePinCard() {
  document.getElementById("pin-card").classList.add("hidden");
}

window.openPinCard = openPinCard;
window.closePinCard = closePinCard;
