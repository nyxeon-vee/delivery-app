"use strict";

// ── Modals ─────────────────────────────────────────────────────────────────

function openAddSlot() {
  document.getElementById("modal-slot").classList.remove("hidden");
  document.getElementById("modal-backdrop").classList.remove("hidden");
}

function openAddOrder() {
  document.getElementById("modal-order").classList.remove("hidden");
  document.getElementById("modal-backdrop").classList.remove("hidden");
}

function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
  document.getElementById("modal-backdrop").classList.add("hidden");
}

function closeAllModals() {
  document.querySelectorAll(".modal").forEach(m => m.classList.add("hidden"));
  document.getElementById("modal-backdrop").classList.add("hidden");
}

window.openAddSlot  = openAddSlot;
window.openAddOrder = openAddOrder;
window.closeModal   = closeModal;
window.closeAllModals = closeAllModals;

// ── Create slot + first route ──────────────────────────────────────────────

async function createSlotAndRoute() {
  const start = document.getElementById("slot-start").value.replace(":", "");
  const end   = document.getElementById("slot-end").value.replace(":", "");
  const slot  = `${start}-${end}`;

  const resp = await fetch(`/manage/${STORE_ID}/${DATE_STR}/${slot}/add_route`, {
    method: "POST",
  });
  if (resp.ok) {
    window.location.reload();
  } else {
    const data = await resp.json();
    alert("Error: " + (data.error || resp.status));
  }
}
window.createSlotAndRoute = createSlotAndRoute;

// ── Add route to existing slot ─────────────────────────────────────────────

async function addRoute(slotStr) {
  const resp = await fetch(`/manage/${STORE_ID}/${DATE_STR}/${slotStr}/add_route`, {
    method: "POST",
  });
  if (resp.ok) {
    window.location.reload();
  } else {
    const data = await resp.json();
    alert("Error: " + (data.error || resp.status));
  }
}
window.addRoute = addRoute;

// ── Save new order ─────────────────────────────────────────────────────────

async function saveOrder() {
  const btn = document.getElementById("save-order-btn");
  const err = document.getElementById("order-error");
  btn.disabled    = true;
  btn.textContent = "Saving…";
  err.classList.add("hidden");

  const body = {
    first_name:     document.getElementById("o-first").value.trim(),
    last_name:      document.getElementById("o-last").value.trim(),
    phone:          document.getElementById("o-phone").value.trim(),
    premise:        document.getElementById("o-premise").value.trim(),
    street:         document.getElementById("o-street").value.trim(),
    postcode:       document.getElementById("o-postcode").value.trim(),
    notes:          document.getElementById("o-notes").value.trim(),
    crates_grocery: parseInt(document.getElementById("o-grocery").value) || 0,
    crates_chilled: parseInt(document.getElementById("o-chilled").value) || 0,
    crates_frozen:  parseInt(document.getElementById("o-frozen").value)  || 0,
  };

  const resp = await fetch(`/manage/${STORE_ID}/${DATE_STR}/add_order`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  const data = await resp.json();

  if (!resp.ok) {
    err.textContent = data.error || "Unknown error";
    err.classList.remove("hidden");
    btn.disabled = false;
    btn.textContent = "Save order";
    return;
  }

  closeAllModals();
  window.location.reload();
}
window.saveOrder = saveOrder;

// ── Assign order to route ──────────────────────────────────────────────────

async function assignOrder(orderId) {
  const select = document.getElementById(`assign-slot-${orderId}`);
  const value  = select.value;
  if (!value) { alert("Pick a slot and route first"); return; }

  const [slotStr, routeIndex] = value.split("|");

  const resp = await fetch(
    `/manage/${STORE_ID}/${DATE_STR}/${slotStr}/${routeIndex}/add_stop`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ order_id: orderId }),
    }
  );

  const data = await resp.json();
  if (resp.ok) {
    window.location.reload();
  } else {
    alert("Error: " + (data.error || resp.status));
  }
}
window.assignOrder = assignOrder;

// ── Optimise / Lock from day view ──────────────────────────────────────────

async function optimiseRoute(slotStr, routeIndex, event) {
  event?.stopPropagation();
  const resp = await fetch(
    `/manage/${STORE_ID}/${DATE_STR}/${slotStr}/${routeIndex}/optimise`,
    { method: "POST" }
  );
  const data = await resp.json();
  if (resp.ok) window.location.reload();
  else alert("Optimise error: " + (data.error || resp.status));
}

async function lockRoute(slotStr, routeIndex, event) {
  event?.stopPropagation();
  if (!confirm(`Lock Route ${routeIndex}? This cannot be undone.`)) return;
  const resp = await fetch(
    `/manage/${STORE_ID}/${DATE_STR}/${slotStr}/${routeIndex}/lock`,
    { method: "POST" }
  );
  const data = await resp.json();
  if (resp.ok) window.location.reload();
  else alert("Lock error: " + (data.error || resp.status));
}

window.optimiseRoute = optimiseRoute;
window.lockRoute     = lockRoute;
