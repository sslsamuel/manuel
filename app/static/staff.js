// Staff review page. Customer text and AI output are untrusted: everything is inserted
// with textContent via el(), never innerHTML (OWASP LLM05: improper output handling).
"use strict";

const ROUTE_ICON = { URGENT_MANUAL_REVIEW: "⚠", ROUTINE_DIAGNOSTIC: "●", MORE_INFORMATION_NEEDED: "?" };
let OPTIONS = null;
let currentRef = null;

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "text") node.textContent = value;
    else if (key === "class") node.className = value;
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value !== null && value !== undefined) node.setAttribute(key, value);
  }
  for (const child of children) if (child !== null && child !== undefined) node.append(child);
  return node;
}

const routeLabel = (route) => (OPTIONS.routes.find((r) => r.value === route) || { label: route }).label;
const humanise = (value) => String(value).toLowerCase().replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());

function routeBadge(route, extraClass = "") {
  return el("span", { class: `route ${route} ${extraClass}`.trim() }, [`${ROUTE_ICON[route] || ""} ${routeLabel(route)}`]);
}

function list(items) {
  return el("ul", {}, items.map((t) => el("li", { text: t })));
}

function facts(pairs) {
  const dl = el("dl", { class: "facts" });
  for (const [term, value] of pairs) dl.append(el("dt", { text: term }), el("dd", { text: value }));
  return dl;
}

// --- Queue -------------------------------------------------------------------

async function loadQueue() {
  const status = document.getElementById("queue-status");
  const ul = document.getElementById("queue");
  try {
    const res = await fetch("/staff/queue");
    const items = await res.json();
    ul.replaceChildren(...items.map((item) => {
      const time = new Date(item.received_at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
      const button = el("button", { type: "button", "aria-current": item.reference === currentRef ? "true" : "false" }, [
        routeBadge(item.route), " ", `${item.make} ${item.model}`,
        el("span", { class: "meta", text: `Received ${time}${item.follow_up_answered ? " · Answered follow-up" : ""}`
          + (item.ai_unavailable ? " · AI unavailable" : "") }),
      ]);
      button.addEventListener("click", () => openCase(item.reference));
      return el("li", {}, [button]);
    }));
    status.textContent = items.length ? `${items.length} case(s) waiting.` : "No cases waiting.";
  } catch {
    status.textContent = "Could not load the queue.";
  }
}

// --- Case view ---------------------------------------------------------------

async function openCase(reference) {
  currentRef = reference;
  const heading = document.getElementById("case-heading");
  const container = document.getElementById("case");
  const res = await fetch(`/staff/cases/${encodeURIComponent(reference)}`);
  if (!res.ok) {
    heading.textContent = "Case unavailable";
    container.replaceChildren(el("div", { class: "error", text: res.status === 409
      ? "A decision has already been recorded for this case." : "This case was not found or has expired." }));
    loadQueue();
    return;
  }
  const view = await res.json();
  const sheet = view.sheet;
  const v = sheet.vehicle;
  heading.textContent = `Case ${reference.slice(0, 8)} · ${v.make} ${v.model}`;

  const vehicleFacts = [["Make / model", `${v.make} ${v.model}`]];
  if (v.year) vehicleFacts.push(["Year", String(v.year)]);
  if (v.mileage !== null) vehicleFacts.push(["Mileage", `${v.mileage.toLocaleString("en-GB")} miles`]);
  vehicleFacts.push(["Warning lights", v.warning_lights.length ? v.warning_lights.map(humanise).join(", ") : "None selected"]);

  const codes = sheet.reason_codes;
  const safetyRule = codes.some((c) => c.startsWith("SAFETY_"));
  // Urgent because a safety rule matched the customer's follow-up answer (D-023). The
  // description was sent to the AI earlier (to write the questions); the answers were not.
  const urgentFromFollowUp = Boolean(view.follow_up) && safetyRule && !sheet.ai_used;
  const aiUnavailable = codes.includes("PROVIDER_ERROR") || codes.includes("PROVIDER_NOT_CONFIGURED");

  const banner = [];
  if (aiUnavailable) {
    const why = codes.includes("PROVIDER_NOT_CONFIGURED") ? "the AI service is not set up on this installation"
      : OPTIONS.provider_error_text[sheet.provider_error_type] || "the AI call failed";
    banner.push(el("div", { class: "error", role: "note" }, [
      el("strong", { text: `AI unavailable: ${why}.` }),
      el("p", { text: "This case was not analysed. Read the customer's description and handle it manually." }),
    ]));
  }

  const reasons = codes.map((c) => OPTIONS.reason_text[c] || c);
  if (urgentFromFollowUp) reasons.push("Found in the customer's follow-up answer, not the original description");

  const aiSection = [];
  if (sheet.extraction) {
    const x = sheet.extraction;
    aiSection.push(
      el("h3", { text: "What the customer reported" }),
      el("p", { class: "ai-label", text: "ⓘ AI-extracted — check with the customer" }),
      facts([
        ["AI's suggested primary system", x.systems.length ? humanise(x.systems[0]) : "None identified"],
        ["Other systems", x.systems.length > 1 ? x.systems.slice(1).map(humanise).join(", ") : "None"],
        ["Symptoms", x.symptoms.length ? x.symptoms.join("; ") : "None listed"],
        ["Warning indicators", x.warning_indicators.length ? x.warning_indicators.join("; ") : "None mentioned"],
        ["Summary", x.staff_summary],
      ]),
    );
  } else {
    const why = urgentFromFollowUp
      ? "AI not used for this decision: a safety rule matched the customer's follow-up answer. "
        + "The original description was sent to the AI earlier, only to write the follow-up questions."
      : sheet.ai_used ? "The AI response could not be used, so nothing AI-generated is shown."
        : safetyRule ? "AI not used: a safety rule matched, so this went straight to manual review."
          : "AI not used for this case.";
    aiSection.push(el("h3", { text: "AI involvement" }), el("p", { class: "notice", text: why }));
  }

  const sentToAi = el("details", {}, [
    el("summary", { text: "What the AI received" }),
    view.text_sent_to_ai === null
      ? el("p", { text: "Not sent to the AI." })
      : el("blockquote", { text: view.text_sent_to_ai }),
    urgentFromFollowUp ? el("p", { class: "hint", text: "The follow-up answers were not sent to the AI." }) : null,
    sheet.redactions_applied.length
      ? el("p", { class: "hint", text: `Removed before sending: ${sheet.redactions_applied.map(humanise).join(", ")}.` })
      : null,
  ]);

  const followUp = [];
  if (view.follow_up) {
    followUp.push(el("h3", { text: "Customer's follow-up answers" }), el("dl", { class: "facts" },
      view.follow_up.flatMap((item) => [el("dt", { text: item.question }),
        el("dd", { text: item.answer === null ? "Not answered" : item.answer })])));
  } else if (view.follow_up_offered) {
    followUp.push(el("h3", { text: "Customer's follow-up answers" }),
      el("p", { class: "hint", text: "Questions were offered to the customer; no answers received yet (they may have skipped). Refresh to check." }));
  }

  container.replaceChildren(
    routeBadge(sheet.route, "route-banner"),
    ...banner,
    el("h3", { text: "Why this route" }),
    list(reasons),
    el("h3", { text: "Vehicle" }),
    facts(vehicleFacts),
    el("h3", { text: "Customer's description" }),
    el("blockquote", { text: view.customer_description }),
    ...followUp,
    sentToAi,
    ...aiSection,
    el("h3", { text: "Provisional preparation" }),
    facts([
      ["Resource (garage's fixed table)", sheet.provisional_resources.join("; ")],
      ["Standard assessment slot", sheet.provisional_slot_minutes
        ? `${sheet.provisional_slot_minutes} minutes (not a repair estimate)` : "To be decided by staff"],
    ]),
    el("h3", { text: "Ask the customer" }),
    list(sheet.missing_information_questions),
    el("details", {}, [el("summary", { text: "Limitations" }), list(sheet.limitations)]),
    el("p", { class: "notice", text: "No booking has been made." }),
    decisionForm(reference, sheet),
  );
  heading.focus();
  loadQueue();
}

// --- Decision form -------------------------------------------------------------

function select(id, labelText, values, labelFor = (x) => x) {
  const s = el("select", { id, name: id }, [el("option", { value: "", text: "No change" }),
    ...values.map((value) => el("option", { value: String(value), text: labelFor(value) }))]);
  return [el("label", { for: id, text: labelText }), s];
}

function decisionForm(reference, sheet) {
  const radio = (value, text) => {
    const id = `decision-${value}`;
    return el("label", { for: id }, [el("input", { type: "radio", name: "decision", id, value }), text]);
  };
  const escalationHint = el("p", { class: "hint", id: "escalation-hint", hidden: true,
    text: "Raising this case to urgent records a safety incident (the automated checks did not flag it). "
      + "Tick the system(s) involved below so the incident shows what was missed." });
  const editBox = el("div", { class: "decision-extra", id: "edit-fields", hidden: true }, [
    ...select("final_route", "New route", OPTIONS.routes.map((r) => r.value), routeLabel),
    escalationHint,
    ...select("final_resource", "New resource", OPTIONS.resources),
    ...select("final_slot_minutes", "New assessment slot", OPTIONS.slot_minutes, (m) => `${m} minutes`),
    el("fieldset", {}, [el("legend", { text: "Corrected vehicle systems (optional)" }),
      el("div", { class: "checks" }, OPTIONS.systems.map((s) => {
        const id = `sys-${s}`;
        return el("label", { for: id }, [el("input", { type: "checkbox", id, name: "corrected_systems", value: s }), humanise(s)]);
      }))]),
  ]);
  const rejectBox = el("div", { class: "decision-extra", id: "reject-fields", hidden: true }, [
    el("p", { class: "hint", text: "Use Reject only when the garage will not take the case. "
      + "If the sheet is wrong (system, route, missed safety issue), use Edit instead." }),
    el("label", { for: "rejection_reason", text: "Why the garage declines it" }),
    el("select", { id: "rejection_reason", name: "rejection_reason" }, [el("option", { value: "", text: "Choose a reason" }),
      ...OPTIONS.rejection_reasons.map((r) => el("option", { value: r, text: humanise(r) }))]),
  ]);
  const message = el("div", { id: "decision-message", "aria-live": "polite" });
  const form = el("form", { id: "decision-form", novalidate: true }, [
    el("fieldset", { class: "radio" }, [el("legend", { text: "Staff decision" }),
      radio("APPROVED", "Approve as suggested"), radio("EDITED", "Edit"), editBox, radio("REJECTED", "Reject (garage declines the case)"), rejectBox]),
    el("button", { type: "submit", text: "Record decision" }),
    message,
  ]);
  form.addEventListener("change", () => {
    const data = new FormData(form);
    const choice = data.get("decision");
    editBox.hidden = choice !== "EDITED";
    rejectBox.hidden = choice !== "REJECTED";
    escalationHint.hidden = !(sheet.route !== "URGENT_MANUAL_REVIEW" && data.get("final_route") === "URGENT_MANUAL_REVIEW");
  });
  form.addEventListener("submit", (event) => submitDecision(event, reference));
  return el("section", { class: "panel", "aria-label": "Staff decision" }, [form]);
}

async function submitDecision(event, reference) {
  event.preventDefault();
  const form = event.target;
  const data = new FormData(form);
  const message = document.getElementById("decision-message");
  const decision = data.get("decision");
  if (!decision) {
    message.replaceChildren(el("div", { class: "error", text: "Choose Approve, Edit or Reject." }));
    return;
  }
  const body = { decision };
  if (decision === "EDITED") {
    if (data.get("final_route")) body.final_route = data.get("final_route");
    if (data.get("final_resource")) body.final_resource = data.get("final_resource");
    if (data.get("final_slot_minutes")) body.final_slot_minutes = Number(data.get("final_slot_minutes"));
    const systems = data.getAll("corrected_systems");
    if (systems.length) body.corrected_systems = systems;
  }
  if (decision === "REJECTED" && data.get("rejection_reason")) body.rejection_reason = data.get("rejection_reason");

  const button = form.querySelector("button[type=submit]");
  button.disabled = true;
  const res = await fetch(`/staff/cases/${encodeURIComponent(reference)}/review`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (res.status === 201) {
    const record = await res.json();
    form.querySelectorAll("input, select, button").forEach((n) => { n.disabled = true; });
    message.replaceChildren(el("div", { class: "success" }, [
      el("strong", { text: `Decision recorded: ${humanise(record.decision)}.` }),
      el("p", { text: `Final route: ${routeLabel(record.final_route)}. The case has been removed from the queue and its description deleted.` }),
      record.safety_escalation
        ? el("p", { text: "Recorded as a safety incident: the automated checks did not flag this case as urgent." })
        : null,
    ]));
    currentRef = null;
    loadQueue();
    return;
  }
  button.disabled = false;
  const text = res.status === 422 ? (decision === "EDITED" ? "An edit must change at least one field."
      : "Choose why the garage declines the case.")
    : res.status === 409 ? "A decision has already been recorded for this case."
    : res.status === 404 ? "This case was not found or has expired."
    : res.status === 429 ? "Too many requests. Please wait a moment." : "Something went wrong.";
  message.replaceChildren(el("div", { class: "error", text }));
}

document.addEventListener("DOMContentLoaded", async () => {
  OPTIONS = await (await fetch("/options")).json();
  document.getElementById("refresh").addEventListener("click", loadQueue);
  loadQueue();
});
