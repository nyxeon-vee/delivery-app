// main.js – index page logic
"use strict";

/** @type {HTMLUListElement} */
const stopList = /** @type {HTMLUListElement} */ (document.getElementById("stop-list"));
/** @type {HTMLSpanElement} */
const stopCount = /** @type {HTMLSpanElement} */ (document.getElementById("stop-count"));
/** @type {HTMLDivElement} */
const errorMsg = /** @type {HTMLDivElement} */ (document.getElementById("error-msg"));
/** @type {HTMLButtonElement} */
const addBtn = /** @type {HTMLButtonElement} */ (document.getElementById("add-btn"));

/**
 * @typedef {{ door: string, postcode: string, full: string, lat: number, lng: number, done: boolean }} Delivery
 */

/**
 * @param {Delivery[]} deliveries
 */
function renderList(deliveries) {
  stopCount.textContent = String(deliveries.length);

  if (deliveries.length === 0) {
    stopList.innerHTML = '<li class="empty-state">No stops yet — add one above.</li>';
    return;
  }

  stopList.innerHTML = deliveries
    .map((d, i) => `
      <li class="stop-item${d.done ? " done" : ""}" id="stop-${i}">
        <span class="stop-num">${String(i + 1).padStart(2, "0")}</span>
        <span class="stop-address">${d.door} ${d.full}</span>
        <span class="stop-coords">${d.lat.toFixed(4)}, ${d.lng.toFixed(4)}</span>
        ${d.done
          ? '<span class="stop-done-badge">✓ Done</span>'
          : `<div class="stop-actions">
               <button class="btn-done"   onclick="markDone(${i})">Done</button>
               <button class="btn-remove" onclick="removeStop(${i})">Remove</button>
             </div>`
        }
      </li>
    `)
    .join("");
}

/** @param {string} msg */
function showError(msg) {
  if (msg) {
    errorMsg.textContent = msg;
    errorMsg.classList.remove("hidden");
  } else {
    errorMsg.classList.add("hidden");
  }
}

async function addStop() {
  const door = /** @type {HTMLInputElement} */ (document.getElementById("door")).value.trim();
  const postcode = /** @type {HTMLInputElement} */ (document.getElementById("postcode")).value.trim();

  if (!door || !postcode) {
    showError("Please fill in both door number and postcode.");
    return;
  }

  showError("");
  addBtn.disabled = true;
  addBtn.textContent = "Adding…";

  try {
    const resp = await fetch("/add_stop", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ door, postcode }),
    });

    /** @type {{ ok?: boolean, deliveries?: Delivery[], error?: string }} */
    const data = await resp.json();

    if (!resp.ok || !data.ok) {
      showError(data.error ?? "Unknown error from server.");
      return;
    }

    renderList(data.deliveries ?? []);
    /** @type {HTMLInputElement} */ (document.getElementById("door")).value = "";
    /** @type {HTMLInputElement} */ (document.getElementById("postcode")).value = "";
  } catch (err) {
    showError(`Network error: ${String(err)}`);
  } finally {
    addBtn.disabled = false;
    addBtn.textContent = "Add";
  }
}

/** @param {number} index */
async function markDone(index) {
  const resp = await fetch(`/mark_done/${index}`, { method: "POST" });
  const data = await resp.json();
  if (data.deliveries) renderList(data.deliveries);
}

/** @param {number} index */
async function removeStop(index) {
  const resp = await fetch(`/remove_stop/${index}`, { method: "DELETE" });
  const data = await resp.json();
  if (data.deliveries) renderList(data.deliveries);
}

async function clearAll() {
  const resp = await fetch("/deliveries");
  /** @type {Delivery[]} */
  const deliveries = await resp.json();
  for (let i = deliveries.length - 1; i >= 0; i--) {
    await fetch(`/remove_stop/${i}`, { method: "DELETE" });
  }
  renderList([]);
}

document.getElementById("postcode")?.addEventListener("keydown", (e) => {
  if (e.key === "Enter") addStop();
});
document.getElementById("door")?.addEventListener("keydown", (e) => {
  if (e.key === "Enter") addStop();
});

window.addStop = addStop;
window.markDone = markDone;
window.removeStop = removeStop;
window.clearAll = clearAll;

(async () => {
  const resp = await fetch("/deliveries");
  const deliveries = await resp.json();
  renderList(deliveries);
})();
