// route.js – live route map page
"use strict";

/**
 * @typedef {{ door: string, postcode: string, full: string, lat: number, lng: number, done: boolean }} Delivery
 */

/** DELIVERIES is injected by Jinja2 in route.html as a global const. */
const deliveries = /** @type {Delivery[]} */ (typeof DELIVERIES !== "undefined" ? DELIVERIES : []);

const remainingBadge = /** @type {HTMLSpanElement} */ (document.getElementById("remaining-badge"));
const routeList = /** @type {HTMLUListElement} */ (document.getElementById("route-list"));
const sidebar = /** @type {HTMLElement} */ (document.querySelector(".sidebar"));
const collapseBtn = /** @type {HTMLButtonElement} */ (document.getElementById("collapse-btn"));

// ── Sidebar collapse ───────────────────────────────────────────────────────

let sidebarOpen = true;

function toggleSidebar() {
  sidebarOpen = !sidebarOpen;
  sidebar.classList.toggle("collapsed", !sidebarOpen);
  collapseBtn.textContent = sidebarOpen ? "◀" : "▶";
  map.invalidateSize(); // tell Leaflet the map size changed
}

window.toggleSidebar = toggleSidebar;

// ── Map setup ──────────────────────────────────────────────────────────────

const defaultCenter = deliveries.length > 0
  ? /** @type {[number, number]} */ ([deliveries[0].lat, deliveries[0].lng])
  : /** @type {[number, number]} */ ([55.8642, -4.2518]); // Glasgow fallback

const map = L.map("map").setView(defaultCenter, 14);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution: "© OpenStreetMap contributors",
  maxZoom: 19,
}).addTo(map);

// ── Markers ────────────────────────────────────────────────────────────────

/** @type {L.Marker[]} */
const markers = [];

/**
 * Build a custom numbered marker icon.
 * @param {number} num
 * @param {boolean} done
 * @returns {L.DivIcon}
 */
function makeIcon(num, done) {
  return L.divIcon({
    className: "",
    html: `<div style="
      background:${done ? "#3ddc84" : "#f5c518"};
      color:#000; width:32px; height:32px; border-radius:50%;
      display:flex; align-items:center; justify-content:center;
      font-family:'Barlow',sans-serif; font-weight:900; font-size:13px;
      border: 2px solid #000; box-shadow:0 2px 6px rgba(0,0,0,0.5);
      opacity:${done ? 0.5 : 1};
    ">${num}</div>`,
    iconSize: [32, 32],
    iconAnchor: [16, 16],
  });
}

deliveries.forEach((d, i) => {
  const marker = L.marker([d.lat, d.lng], { icon: makeIcon(i + 1, d.done) })
    .addTo(map)
    .bindPopup(`<strong>${d.door} ${d.full}</strong><br/>${d.lat.toFixed(5)}, ${d.lng.toFixed(5)}`);
  markers.push(marker);
});

// Draw a polyline connecting stops in order
if (deliveries.length > 1) {
  const latlngs = deliveries.map((d) => /** @type {[number, number]} */ ([d.lat, d.lng]));
  L.polyline(latlngs, { color: "#f5c518", weight: 2, dashArray: "6 6", opacity: 0.6 }).addTo(map);
}

// Fit map to all stops
if (deliveries.length > 0) {
  const bounds = L.latLngBounds(deliveries.map((d) => [d.lat, d.lng]));
  map.fitBounds(bounds, { padding: [40, 40] });
}

// ── Sidebar ────────────────────────────────────────────────────────────────

/** @param {Delivery[]} list */
function updateRemainingBadge(list) {
  const remaining = list.filter((d) => !d.done).length;
  remainingBadge.textContent = `${remaining} left`;
}

/** Render the sidebar stop list. @param {Delivery[]} list */
function renderSidebar(list) {
  updateRemainingBadge(list);

  if (list.length === 0) {
    routeList.innerHTML = '<li class="empty-state">No stops on this route.</li>';
    return;
  }

  routeList.innerHTML = list
    .map(
      (d, i) => `
      <li class="route-stop-item${d.done ? " done" : ""}"
          onclick="panTo(${d.lat}, ${d.lng})">
        <span class="stop-address">${d.door} ${d.full}</span>
        <span class="stop-coords">${d.lat.toFixed(4)}, ${d.lng.toFixed(4)}</span>
        <button
          class="btn-done-route"
          onclick="event.stopPropagation(); markDone(${i})"
          ${d.done ? "disabled" : ""}>
          ${d.done ? "✓ Delivered" : "Mark as delivered"}
        </button>
        <button
          class="btn-navigate-route"
          onclick="window.open('https://www.google.com/maps/dir/?api=1&destination=${d.lat},${d.lng}', '_blank')">
          Navigate
        </button>
      </li>
    `
    )
    .join("");
}

/**
 * Pan the map to a lat/lng.
 * @param {number} lat
 * @param {number} lng
 */
function panTo(lat, lng) {
  map.setView([lat, lng], 16, { animate: true });
}

/**
 * Mark delivery at index as done, update marker + sidebar.
 * @param {number} index
 */
async function markDone(index) {
  const resp = await fetch(`/mark_done/${index}`, { method: "POST" });
  /** @type {{ ok: boolean, deliveries: Delivery[] }} */
  const data = await resp.json();

  if (data.ok && data.deliveries) {
    markers[index]?.setIcon(makeIcon(index + 1, true));
    renderSidebar(data.deliveries);
  }
}

window.panTo = panTo;
window.markDone = markDone;

// Initial render
renderSidebar(deliveries);