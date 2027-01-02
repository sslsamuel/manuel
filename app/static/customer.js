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

function messageBox(kind, title, lines = []) {
  return el("div", { class: kind }, [el("strong", { text: title }), ...lines.map((t) => el("p", { text: t }))]);
}

function renderMessage(kind, title, lines = []) {
  const result = document.getElementById("result");
  result.replaceChildren(messageBox(kind, title, lines));
  result.focus();
}

// Optional follow-up questions (FR-13, D-023): one round, separate boxes, all optional.
const MAX_ANSWER_CHARS = 300;

function followUpForm(reference, questions) {
  const form = el("form", { id: "follow-up-form", class: "panel", novalidate: "" });
  const fieldset = el("fieldset", {}, [
    el("legend", { text: "A few quick questions to help our staff prepare (optional)" }),
    el("p", { id: "follow-up-hint", class: "hint",
      text: "Answer any you can, in English. Leave a box empty if you're not sure. Please don't include names or contact details." }),
  ]);
  questions.forEach((question, i) => {
    const id = `follow-up-${i}`;
    fieldset.append(
      el("label", { for: id, text: question }),
      el("textarea", { id, name: id, maxlength: String(MAX_ANSWER_CHARS), rows: "2", "aria-describedby": "follow-up-hint" }),
    );
  });
  const send = el("button", { type: "submit", id: "follow-up-send", text: "Send answers" });
  const skip = el("button", { type: "button", class: "secondary", id: "follow-up-skip", text: "Skip" });
  form.append(fieldset, el("p", { id: "follow-up-error", class: "field-error", hidden: "" }), send, " ", skip);
  form.addEventListener("submit", (event) => submitFollowUp(event, reference, questions.length));
  skip.addEventListener("click", () => renderMessage("success", "No problem.",
    [`Your reference: ${reference}`, "A member of staff will review your request."]));
  return form;
}

function renderAcknowledgement(ack) {
  const result = document.getElementById("result");
  const box = messageBox("success", ack.message, [`Your reference: ${ack.reference}`, ack.safety_notice]);
  const questions = Array.isArray(ack.follow_up_questions) ? ack.follow_up_questions : [];
  result.replaceChildren(box, ...(questions.length ? [followUpForm(ack.reference, questions)] : []));
  result.focus();
}

async function submitFollowUp(event, reference, count) {
  event.preventDefault();
  const form = event.target;
  const error = document.getElementById("follow-up-error");
  error.hidden = true;
  const answers = [];
  for (let i = 0; i < count; i += 1) {
    const value = form.elements[`follow-up-${i}`].value.trim();
    answers.push(value === "" ? null : value);
  }
  if (answers.every((a) => a === null)) {
    error.textContent = "Please answer at least one question, or choose Skip.";
    error.hidden = false;
    return;
  }
  const button = document.getElementById("follow-up-send");
  button.disabled = true;
  button.textContent = "Sending…";
  try {
    const res = await fetch(`/intake/${encodeURIComponent(reference)}/follow-up`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    });
    if (res.status === 201) {
      const ack = await res.json();
      renderMessage("success", ack.message, [`Your reference: ${reference}`, ack.safety_notice]);
      return;
    }
    if (res.status === 409 || res.status === 404) {
      const body = await res.json().catch(() => ({}));
      renderMessage("error", body.detail || "Your answers could not be added.",
        [`Your reference: ${reference}`, "Please call the garage if you have more to tell us."]);
      return;
    }
    error.textContent = res.status === 422
      ? `Please keep each answer under ${MAX_ANSWER_CHARS} characters.`
      : res.status === 429
        ? "Too many requests. Please wait a minute and try again."
        : "Something went wrong. Please try again later or call the garage.";
    error.hidden = false;
  } catch {
    error.textContent = "Could not reach the server. Please try again later or call the garage.";
    error.hidden = false;
  } finally {
    button.disabled = false;
    button.textContent = "Send answers";
  }
}

async function submitForm(event) {
  event.preventDefault();
  clearErrors();
  const form = event.target;
  const button = document.getElementById("submit");
  button.disabled = true;
  button.textContent = "Sending… this can take up to a minute";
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
      renderAcknowledgement(ack);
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
    button.textContent = "Send";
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
