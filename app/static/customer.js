// Customer intake page. All dynamic text is inserted with textContent (never innerHTML).
"use strict";

const LIGHT_LABELS = {
  ENGINE_MANAGEMENT: "Engine management", BRAKE_SYSTEM: "Brake system", ABS: "ABS",
  OIL_PRESSURE: "Oil pressure", COOLANT_TEMPERATURE: "Coolant temperature",
  BATTERY_CHARGING: "Battery / charging", AIRBAG: "Airbag", TYRE_PRESSURE: "Tyre pressure",
  POWER_STEERING: "Power steering", GLOW_PLUG: "Glow plug", DPF: "Diesel particulate filter", OTHER: "Other",
};

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "text") node.textContent = value;
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) node.append(child);
  return node;
}

function showFieldError(field, message) {
  const p = document.getElementById(`${field}-error`);
  const input = document.getElementById(field);
  if (!p || !input) return false;
  p.textContent = message;
  p.hidden = false;
  input.setAttribute("aria-invalid", "true");
  return true;
}

function clearErrors() {
  document.querySelectorAll(".field-error").forEach((p) => { p.hidden = true; p.textContent = ""; });
  document.querySelectorAll("[aria-invalid]").forEach((n) => n.removeAttribute("aria-invalid"));
}

const FIELD_MESSAGES = {
  make: "Please enter the make (letters, numbers, spaces or hyphens).",
  model: "Please enter the model (letters, numbers, spaces or hyphens).",
  year: "Please enter a year between 1950 and next year, or leave it blank.",
  mileage: "Please enter a mileage between 0 and 500,000, or leave it blank.",
  description: "Please describe the problem in 10 to 1000 characters.",
};

async function loadWarningLights() {
  const container = document.getElementById("warning-lights");
  try {
    const res = await fetch("/options");
    const options = await res.json();
    for (const value of options.warning_lights) {
      const id = `light-${value}`;
      const input = el("input", { type: "checkbox", id, name: "warning_lights", value });
      container.append(el("label", { for: id }, [input, LIGHT_LABELS[value] || value]));
    }
  } catch {
    container.append(el("p", { class: "hint", text: "Warning-light options could not be loaded." }));
  }
}

function buildPayload(form) {
  const data = new FormData(form);
  const payload = {
    make: String(data.get("make") || "").trim(),
    model: String(data.get("model") || "").trim(),
    description: String(data.get("description") || ""),
    warning_lights: data.getAll("warning_lights").map(String),
  };
  for (const field of ["year", "mileage"]) {
    const raw = String(data.get(field) || "").trim();
    if (raw !== "") payload[field] = Number(raw);
  }
  return payload;
}

function renderMessage(kind, title, lines = []) {
  const result = document.getElementById("result");
  result.replaceChildren(el("div", { class: kind }, [el("strong", { text: title }), ...lines.map((t) => el("p", { text: t }))]));
  result.focus();
}

async function submitForm(event) {
  event.preventDefault();
  clearErrors();
  const form = event.target;
  const button = document.getElementById("submit");
  button.disabled = true;
  try {
    const res = await fetch("/intake", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildPayload(form)),
    });
    if (res.status === 201) {
      const ack = await res.json();
      form.reset();
      updateCount();
      renderMessage("success", ack.message, [`Your reference: ${ack.reference}`, ack.safety_notice]);
    } else if (res.status === 422) {
      const body = await res.json();
      let shown = false;
      for (const err of body.errors || []) {
        const field = String(err.field).split(".")[0];
        if (FIELD_MESSAGES[field]) shown = showFieldError(field, FIELD_MESSAGES[field]) || shown;
      }
      renderMessage("error", "Please check the highlighted fields.", shown ? [] : ["Some details could not be accepted."]);
    } else if (res.status === 429) {
      renderMessage("error", "Too many requests.", ["Please wait a minute and try again."]);
    } else if (res.status === 413) {
      renderMessage("error", "That request is too large.", ["Please shorten the description."]);
    } else {
      renderMessage("error", "Something went wrong.", ["Please try again later or call the garage."]);
    }
  } catch {
    renderMessage("error", "Could not reach the server.", ["Please try again later or call the garage."]);
  } finally {
    button.disabled = false;
  }
}

function updateCount() {
  const text = document.getElementById("description").value;
  document.getElementById("description-count").textContent = `${text.length} / 1000 characters`;
}

document.addEventListener("DOMContentLoaded", () => {
  loadWarningLights();
  document.getElementById("intake-form").addEventListener("submit", submitForm);
  document.getElementById("description").addEventListener("input", updateCount);
});
