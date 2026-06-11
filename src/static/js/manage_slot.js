"use strict";

// ── Scatter graph (predicted vs actual) ───────────────────────────────────

// Extract minutes-from-midnight from an ISO 8601 string without Date parsing.
// The backend sends timestamps in Swiss local time (+02:00/+01:00), so we
// just read the clock digits directly — no getHours() / timezone conversion.
function isoToMins(iso) {
  const m = iso.match(/T(\d{2}):(\d{2}):(\d{2})/);
  return m ? parseInt(m[1]) * 60 + parseInt(m[2]) + parseInt(m[3]) / 60 : NaN;
}

const SLOT_START_MINS = SLOT_START_H * 60 + SLOT_START_M;
const SLOT_END_MINS   = SLOT_END_H   * 60 + SLOT_END_M;
const SLOT_DURATION   = SLOT_END_MINS - SLOT_START_MINS; // minutes
const LOADING_MINS    = 20;

ROUTES.forEach((route) => {
  const stops = window[`routeStops_${route.index}`];
  if (!stops || !stops.length) return;

  const canvas = document.getElementById(`scatter-${route.index}`);
  if (!canvas) return;

  const depot        = window[`routeDepot_${route.index}`] || null;
  const depotToFirst = window[`routeDepotToFirst_${route.index}`] || 0;
  const observer = new ResizeObserver((entries) => {
    for (const entry of entries) {
      if (entry.contentRect.width > 0) {
        drawScatter(canvas, stops, route.index, depot, depotToFirst);
        observer.disconnect();
      }
    }
  });
  observer.observe(canvas);
});

/**
 * Draw a scatter plot on a canvas element.
 * X axis: time (slot start → slot end)
 * Y axis: stop number (1 → n)
 * Grey dots: predicted arrival time
 * Blue dots: actual arrival time (if driver has parked)
 *
 * @param {HTMLCanvasElement} canvas
 * @param {Array} stops
 * @param {number} routeIndex
 */
function drawScatter(canvas, stops, routeIndex, depot, depotToFirst) {
  window.onerror = (msg, src, line, col, err) => {
  console.error("JS Error:", msg, "at", src, line, col, err);
};
  try {
  const PAD   = { top: 16, right: 48, bottom: 32, left: 36 };
  const W     = canvas.offsetWidth  || 300;
  const H     = 180;
  canvas.width  = W;
  canvas.height = H;

  const ctx   = canvas.getContext("2d");
  const n     = stops.length;

  // ── Colours from CSS vars (read from body) ────────────────────────────
  const cs    = getComputedStyle(document.body);
  const COL_SURFACE  = cs.getPropertyValue("--surface-2").trim()  || "#222";
  const COL_BORDER   = cs.getPropertyValue("--border").trim()     || "#2e2e2e";
  const COL_MUTED    = cs.getPropertyValue("--text-muted").trim() || "#7a7a7a";
  const COL_TEXT     = cs.getPropertyValue("--text").trim()       || "#e8e8e8";
  const COL_ACCENT   = cs.getPropertyValue("--accent").trim()     || "#f5c518";
  const COL_GREEN    = cs.getPropertyValue("--green").trim()      || "#3ddc84";

  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top  - PAD.bottom;

  // ── Helpers ───────────────────────────────────────────────────────────

  /** Map minutes-from-midnight to canvas X */
  function xOf(mins) {
    return PAD.left + ((mins - SLOT_START_MINS) / SLOT_DURATION) * plotW;
  }

  /** Map stop index (1-based) to canvas Y */
  function yOf(idx) {
    return PAD.top + plotH - ((idx - 0.5) / n) * plotH;
  }

  // ── Background ────────────────────────────────────────────────────────
  ctx.fillStyle = COL_SURFACE;
  ctx.fillRect(0, 0, W, H);

  // ── Loading zone (red tint for first 20 minutes) ──────────────────────
  const loadingEndX = xOf(SLOT_START_MINS + LOADING_MINS);
  ctx.fillStyle = "rgba(255,90,90,0.10)";
  ctx.fillRect(PAD.left, PAD.top, loadingEndX - PAD.left, plotH);
  // Loading zone label
  ctx.fillStyle = "rgba(255,90,90,0.5)";
  ctx.font      = "9px monospace";
  ctx.textAlign = "left";
  ctx.fillText("loading", PAD.left + 2, PAD.top + plotH - 4);

  // ── Grid lines ────────────────────────────────────────────────────────
  ctx.strokeStyle = COL_BORDER;
  ctx.lineWidth   = 1;
  // Horizontal grid per stop
  for (let i = 1; i <= n; i++) {
    const y = yOf(i);
    ctx.beginPath();
    ctx.moveTo(PAD.left, y);
    ctx.lineTo(PAD.left + plotW, y);
    ctx.stroke();
  }
  // Vertical grid every 30 min
  for (let m = SLOT_START_MINS; m <= SLOT_END_MINS; m += 30) {
    const x = xOf(m);
    ctx.beginPath();
    ctx.moveTo(x, PAD.top);
    ctx.lineTo(x, PAD.top + plotH);
    ctx.stroke();
  }

  // ── Axes ──────────────────────────────────────────────────────────────
  ctx.strokeStyle = COL_MUTED;
  ctx.lineWidth   = 1.5;
  ctx.beginPath();
  ctx.moveTo(PAD.left, PAD.top);
  ctx.lineTo(PAD.left, PAD.top + plotH);
  ctx.lineTo(PAD.left + plotW, PAD.top + plotH);
  ctx.stroke();

  // ── Axis labels ───────────────────────────────────────────────────────
  ctx.fillStyle  = COL_MUTED;
  ctx.font       = `11px monospace`;
  ctx.textAlign  = "center";

  // X labels: slot start and end
  function fmtMins(m) {
    const h = Math.floor(m / 60).toString().padStart(2, "0");
    const min = (m % 60).toString().padStart(2, "0");
    return `${h}:${min}`;
  }
  ctx.fillText(fmtMins(SLOT_START_MINS), PAD.left, H - 6);
  ctx.fillText(fmtMins(SLOT_END_MINS),   PAD.left + plotW, H - 6);

  // Y label: "stops"
  ctx.save();
  ctx.translate(W - 10, PAD.top + plotH / 2);
  ctx.rotate(-Math.PI / 2);
  ctx.textAlign = "center";
  ctx.fillText("stops", 0, 0);
  ctx.restore();

  // Y tick labels (stop numbers)
  ctx.textAlign = "right";
  for (let i = 1; i <= n; i++) {
    ctx.fillText(String(i), PAD.left - 4, yOf(i) + 4);
  }

  // ── Predicted dots (grey) ─────────────────────────────────────────────
  // Depot depart is always at slot_start + loading_time
  const depotDepartX = xOf(SLOT_START_MINS + LOADING_MINS);
  const depotDepartY = PAD.top + plotH + 8; // below the plot area

  let cumMins = SLOT_START_MINS + LOADING_MINS + (depotToFirst / 60);
  const predictedPoints = stops.map((stop, idx) => {
    const arrivalMins = cumMins;
    cumMins += (stop.est_seconds + (stop.drive_to_next || 0)) / 60;
    return { x: xOf(arrivalMins), y: yOf(idx + 1), stop };
  });
  const depotReturnX = xOf(cumMins);  // predicted return time

  // Draw predicted line
  ctx.strokeStyle = COL_BORDER;
  ctx.lineWidth   = 1;
  ctx.setLineDash([4, 4]);
  ctx.beginPath();
  predictedPoints.forEach((p, i) => {
    if (i === 0) ctx.moveTo(p.x, p.y);
    else ctx.lineTo(p.x, p.y);
  });
  ctx.stroke();
  ctx.setLineDash([]);

  // Draw predicted dots
  predictedPoints.forEach((p) => {
    ctx.beginPath();
    ctx.arc(p.x, p.y, 5, 0, Math.PI * 2);
    ctx.fillStyle = p.stop.flagged ? "#ff5a5a88" : COL_MUTED;
    ctx.fill();
  });

  // ── Depot predicted markers (diamond shape) ──────────────────────────
  function drawDiamond(x, y, size, color) {
    ctx.beginPath();
    ctx.moveTo(x, y - size);
    ctx.lineTo(x + size, y);
    ctx.lineTo(x, y + size);
    ctx.lineTo(x - size, y);
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
  }

  // Depart diamond at bottom edge of plot
  drawDiamond(depotDepartX, PAD.top + plotH, 5, "rgba(100,180,255,0.8)");
  // Return diamond
  if (depotReturnX <= PAD.left + plotW) {
    drawDiamond(depotReturnX, PAD.top + plotH, 5, "rgba(100,180,255,0.5)");
  }

  // ── Actual depot dots ─────────────────────────────────────────────────
  if (depot) {
    [
      { info: depot.start, label: "depart" },
      { info: depot.end,   label: "return" },
    ].forEach(({ info, label }) => {
      if (!info.completed_at) return;
      const mins = isoToMins(info.completed_at);
      if (isNaN(mins)) return;
      const x = xOf(mins);
      drawDiamond(x, PAD.top + plotH, 6, "#64b4ff");
    });
  }

  // ── Actual dots (green/accent) ────────────────────────────────────────
  const actualPoints = stops
    .map((stop, idx) => {
      if (!stop.completed_at) return null;
      const mins = isoToMins(stop.completed_at);
      if (isNaN(mins)) return null;
      return { x: xOf(mins), y: yOf(idx + 1), stop };
    })
    .filter(Boolean);

  if (actualPoints.length > 1) {
    ctx.strokeStyle = COL_GREEN;
    ctx.lineWidth   = 1.5;
    ctx.beginPath();
    actualPoints.forEach((p, i) => {
      if (i === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    });
    ctx.stroke();
  }

  actualPoints.forEach((p) => {
    ctx.beginPath();
    ctx.arc(p.x, p.y, 6, 0, Math.PI * 2);
    ctx.fillStyle = COL_GREEN;
    ctx.fill();
    ctx.strokeStyle = "#000";
    ctx.lineWidth = 1.5;
    ctx.stroke();
  });

  // ── Legend ────────────────────────────────────────────────────────────
  ctx.font      = "11px monospace";
  ctx.textAlign = "left";

  // predicted
  ctx.beginPath();
  ctx.arc(PAD.left + 8, PAD.top + 8, 4, 0, Math.PI * 2);
  ctx.fillStyle = COL_MUTED;
  ctx.fill();
  ctx.fillStyle = COL_MUTED;
  ctx.fillText("predicted", PAD.left + 16, PAD.top + 12);

  // actual
  ctx.beginPath();
  ctx.arc(PAD.left + 90, PAD.top + 8, 4, 0, Math.PI * 2);
  ctx.fillStyle = COL_GREEN;
  ctx.fill();
  ctx.fillStyle = COL_GREEN;
  ctx.fillText("actual", PAD.left + 98, PAD.top + 12);

  // depot diamond
  drawDiamond(PAD.left + 158, PAD.top + 8, 4, "#64b4ff");
  ctx.fillStyle = "#64b4ff";
  ctx.fillText("depot", PAD.left + 166, PAD.top + 12);
  // ── Hover tooltip ─────────────────────────────────────────────────────
  const tooltip = document.getElementById("scatter-tooltip");
if (!tooltip) { console.error("scatter-tooltip div not found"); return; }

  canvas.addEventListener("mousemove", (e) => {
    const rect    = canvas.getBoundingClientRect();
    const mouseX  = e.clientX - rect.left;
    const mouseY  = e.clientY - rect.top;
    const scaleX  = canvas.width  / rect.width;
    const scaleY  = canvas.height / rect.height;
    const cx      = mouseX * scaleX;
    const cy      = mouseY * scaleY;

    // Check predicted dots
    let hit = null;

    predictedPoints.forEach((p, i) => {
      const dx = cx - p.x;
      const dy = cy - p.y;
      if (Math.sqrt(dx*dx + dy*dy) < 10) {
        const s = stops[i];
        hit = {
          label:         `Stop ${i + 1}`,
          address:       s.address || null,
          customer:      s.customer || null,
          predicted:     s.predicted_arrival || "–",
          actual:        null,
          flagged:       s.flagged,
          crates:        s.total_crates || null,
          drive_to_next: s.drive_to_next || 0,
        };
      }
    });

    actualPoints.forEach((p) => {
      const dx = cx - p.x;
      const dy = cy - p.y;
      if (Math.sqrt(dx*dx + dy*dy) < 10) {
        const tm = p.stop.completed_at.match(/T(\d{2}):(\d{2})/);
        hit = {
          label:         `Stop ${p.stop.position}`,
          address:       p.stop.address || null,
          customer:      p.stop.customer || null,
          predicted:     p.stop.predicted_arrival || "–",
          actual:        tm ? `${tm[1]}:${tm[2]}` : "–",
          flagged:       p.stop.flagged,
          crates:        p.stop.total_crates || null,
          drive_to_next: p.stop.drive_to_next || 0,
        };
      }
    });

    if (hit) {
      let html = `<strong>${hit.label}</strong><br/>`;
      if (hit.address)  html += `<span style="color:#aaa">${hit.address}</span><br/>`;
      if (hit.customer) html += `<span style="color:#aaa">${hit.customer}</span><br/>`;
      html += `⏱ Predicted: ${hit.predicted}<br/>`;
      if (hit.actual)   html += `✓ Actual: <span style="color:#3ddc84">${hit.actual}</span><br/>`;
      if (hit.crates)   html += `📦 ${hit.crates} crates`;
      if (hit.drive_to_next) html += ` · 🚗 ${Math.round(hit.drive_to_next / 60)}min to next`;
      html += "<br/>";
      if (hit.flagged)  html += `<span style="color:#ff5a5a">⚠ Overflow</span>`;
      tooltip.innerHTML = html;
      tooltip.style.display  = "block";
      tooltip.style.left     = `${e.clientX + 14}px`;
      tooltip.style.top      = `${e.clientY - 10}px`;
      canvas.style.cursor    = "pointer";
    } else {
      tooltip.style.display  = "none";
      canvas.style.cursor    = "default";
    }
  });

  canvas.addEventListener("mouseleave", () => {
    tooltip.style.display = "none";
  });
} catch(e) {
    console.error(`drawScatter route ${routeIndex}:`, e);
  }
}

 

// ── Per-route Leaflet maps ─────────────────────────────────────────────────

ROUTES.forEach((route) => {
  const el = document.getElementById(`map-${route.index}`);
  if (!el) return;

  const validStops = route.stops.filter(s => s.park_lat && s.park_lng);
  if (!validStops.length) return;

  let mapInitialised = false;

  const observer = new ResizeObserver(() => {
    if (mapInitialised) return;
    if (el.offsetWidth === 0 || el.offsetHeight === 0) return;

    mapInitialised = true;
    observer.disconnect();

    const map = L.map(el, { zoomControl: false });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap contributors", maxZoom: 19,
    }).addTo(map);

    validStops.forEach((stop) => {
      const icon = L.divIcon({
        className: "",
        html: `<div style="
          background:${stop.done ? "#3ddc84" : "#f5c518"};
          color:#000; width:24px; height:24px; border-radius:50%;
          display:flex; align-items:center; justify-content:center;
          font-weight:900; font-size:11px; border:2px solid #000;
          opacity:${stop.done ? 0.5 : 1};">${stop.position}</div>`,
        iconSize: [24, 24], iconAnchor: [12, 12],
      });
      L.marker([stop.park_lat, stop.park_lng], { icon })
        .addTo(map)
        .bindPopup(`${stop.premise} ${stop.street}`);
    });

    if (validStops.length > 1) {
      L.polyline(
        validStops.map(s => [s.park_lat, s.park_lng]),
        { color: "#f5c518", weight: 2, dashArray: "4 4", opacity: 0.5 }
      ).addTo(map);
    }

    const bounds = L.latLngBounds(validStops.map(s => [s.park_lat, s.park_lng]));
    map.fitBounds(bounds, { padding: [20, 20] });
  });

  observer.observe(el);
});

// ── Optimise / Lock / Remove ───────────────────────────────────────────────

async function optimiseRoute(slotStr, routeIndex) {
  const resp = await fetch(`/manage/${STORE_ID}/${DATE_STR}/${slotStr}/${routeIndex}/optimise`, { method: "POST" });
  const data = await resp.json();
  if (resp.ok) window.location.reload();
  else alert("Optimise error: " + (data.error || resp.status));
}

async function lockRoute(slotStr, routeIndex) {
  if (!confirm(`Lock Route ${routeIndex}? This cannot be undone.`)) return;
  const resp = await fetch(`/manage/${STORE_ID}/${DATE_STR}/${slotStr}/${routeIndex}/lock`, { method: "POST" });
  const data = await resp.json();
  if (resp.ok) window.location.reload();
  else alert("Lock error: " + (data.error || resp.status));
}

async function removeStop(slotStr, routeIndex, stopPosition) {
  if (!confirm("Remove this stop?")) return;
  const resp = await fetch(`/manage/${STORE_ID}/${DATE_STR}/${slotStr}/${routeIndex}/remove_stop/${stopPosition}`, { method: "DELETE" });
  const data = await resp.json();
  if (resp.ok) window.location.reload();
  else alert("Error: " + (data.error || resp.status));
}

window.optimiseRoute = optimiseRoute;
window.lockRoute     = lockRoute;
window.removeStop    = removeStop;

// ── Drag and drop rearrange ───────────────────────────────────────────────

/** @type {HTMLElement | null} */
let dragSrc = null;

function dragStart(e) {
  dragSrc = e.currentTarget;
  e.currentTarget.classList.add("dragging");
  e.dataTransfer.effectAllowed = "move";
  e.dataTransfer.setData("text/plain", e.currentTarget.dataset.stopId);
}

function dragOver(e) {
  e.preventDefault();
  e.dataTransfer.dropEffect = "move";
  if (e.currentTarget !== dragSrc) {
    e.currentTarget.classList.add("drag-over");
  }
}

function dragEnd(e) {
  e.currentTarget.classList.remove("dragging");
  document.querySelectorAll(".drag-over").forEach(el => el.classList.remove("drag-over"));
}

async function drop(e) {
  e.preventDefault();
  const target = e.currentTarget;
  target.classList.remove("drag-over");

  if (!dragSrc || dragSrc === target) return;
  if (dragSrc.dataset.route !== target.dataset.route) return;

  const routeIndex = parseInt(dragSrc.dataset.route);
  const list       = target.closest(".route-stop-list");

  const cards  = [...list.querySelectorAll("[data-stop-id]")];
  const srcIdx = cards.indexOf(dragSrc);
  const tgtIdx = cards.indexOf(target);

  if (srcIdx < tgtIdx) {
    target.after(dragSrc);
  } else {
    target.before(dragSrc);
  }

  const newOrder = [...list.querySelectorAll("[data-stop-id]")]
    .map(el => parseInt(el.dataset.stopId));

  const resp = await fetch(
    `/manage/${STORE_ID}/${DATE_STR}/${SLOT_STR}/${routeIndex}/rearrange`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ positions: newOrder }),
    }
  );

  const data = await resp.json();
  if (resp.ok) {
    window.location.reload();
  } else {
    alert("Rearrange error: " + (data.error || resp.status));
    window.location.reload();
  }
}

window.dragStart = dragStart;
window.dragOver  = dragOver;
window.dragEnd   = dragEnd;
window.drop      = drop;
