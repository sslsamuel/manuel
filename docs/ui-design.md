# UI design — staff intake and review page (FR-10, NFR-10)

_Draft v1, 2026-12-24, for review before implementation (issue #14)._

## Purpose and scope

One page that lets a service advisor enter a customer's description, see the
provisional preparation sheet, and **approve, edit or reject** it. Staff decisions
are recorded as non-identifying metadata. **No booking is ever created.**

In a real deployment the customer form and the staff review would be separate
screens used by different people. The PoC combines them on one page so the full
flow can be demonstrated and screenshotted; the page is labelled accordingly.

Out of scope: login, multiple users, scheduling, styling beyond clarity, any
frontend framework (plain HTML/CSS/JS served by FastAPI).

## Starting point: Assessment 001 slide 5

The 001 "prototype walkthrough" slide showed an *illustrative* three-panel interface:

| 001 panel | 001 content |
|---|---|
| Customer intake | Vehicle, mileage, warning lights, "describe the problem" |
| Structured extraction | Primary system, secondary signal, safety cue, missing question, **model confidence: "advisory only"**, banner "Safety rule requires manual review" |
| Garage prep sheet | URGENT MANUAL REVIEW banner, provisional bay, required skill, **initial slot: 45 minutes**, **evidence: text + mileage + MOT context**, next question, **Approve** button, **Edit / reject** link |

V1 keeps the three-panel flow and changes the following, each traceable to a decision:

| # | Change from 001 | Reason |
|---|---|---|
| 1 | For urgent cases the extraction panel says **"AI not used — safety rule matched"** instead of showing AI output | Red flags bypass the model (D-006); the 001 mock-up showed AI extraction on an urgent brake case |
| 2 | "Model confidence" removed; replaced by **reason codes in plain English** | Model self-reported confidence is not calibrated (D-005) |
| 3 | "Initial slot: 45 minutes" removed | Duration estimates/scheduling are out of scope; nothing in V1 could justify a number |
| 4 | "Evidence: MOT context" removed | DVSA integration deferred (D-003) |
| 5 | "Provisional bay" + "required skill" merged into **provisional resource**, labelled as coming from the garage's fixed table | Resource mapping is deterministic (FR-08); makes clear the AI did not choose it |
| 6 | "Edit / reject" link split into **separate Edit and Reject actions with structured choices**; no free-text note | Records must be analysable (override rate, reasons) and free text is where personal data leaks in (D-013) |
| 7 | Added: hint not to include names or contact details; **redaction notice** (e.g. "2 items removed: phone, name"); limitations; **"No booking has been made"** | Data minimisation and transparency (FR-04, NFR-08) |
| 8 | AI-extracted content labelled **"AI-extracted — check with the customer"** | Staff must not mistake extraction for diagnosis |

## Wireframe

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ Manuel AI — intake preparation (proof of concept · synthetic data only)              │
│ Provisional suggestions for staff review. Not a diagnosis. No bookings are made.     │
├────────────────────────┬───────────────────────────────┬─────────────────────────────┤
│ 1. CUSTOMER INTAKE     │ 2. WHAT THE CUSTOMER REPORTED │ 3. PREPARATION SHEET        │
│                        │                               │                             │
│ Make*      [Ford     ] │ ⓘ AI-extracted — check with   │ ┌─────────────────────────┐ │
│ Model*     [Focus    ] │   the customer                │ │ ⚠ URGENT MANUAL REVIEW  │ │
│ Year       [2017     ] │                               │ │   (text + icon, not     │ │
│ Mileage    [82000    ] │ Systems:  Brakes              │ │    colour alone)        │ │
│                        │ Symptoms: • pedal soft        │ └─────────────────────────┘ │
│ Warning lights         │           • car pulls left    │ Why this route:             │
│ ☐ Engine  ☐ Brake      │ Warning lights: none          │ • Safety rule: braking      │
│ ☐ ABS     ☐ Oil        │ Summary: "Customer reports…"  │   impairment                │
│ ☐ Coolant ☐ Battery …  │                               │                             │
│                        │ — or, for urgent cases —      │ Provisional resource        │
│ Describe the problem*  │ "AI not used: a safety rule   │ (garage's fixed table):     │
│ ┌────────────────────┐ │  matched, so this went        │ Senior technician: urgent   │
│ │                    │ │  straight to manual review."  │ manual review               │
│ └────────────────────┘ │                               │                             │
│ 0 / 1000               │ ⓘ 2 items removed before AI:  │ Ask the customer:           │
│ Please don't include   │   phone, name                 │ • When did it start?        │
│ names or contact       │                               │                             │
│ details.               │                               │ Limitations (always shown)  │
│                        │                               │ No booking has been made.   │
│ [ Prepare sheet ]      │                               │                             │
│                        │                               │ ── STAFF DECISION ───────── │
│                        │                               │ ( ) Approve                 │
│                        │                               │ ( ) Edit → route [▼]        │
│                        │                               │            resource [▼]     │
│                        │                               │ ( ) Reject → reason [▼]     │
│                        │                               │ [ Record decision ]         │
│                        │                               │ ✓ Decision recorded (ID…)   │
└────────────────────────┴───────────────────────────────┴─────────────────────────────┘
```

On narrow screens the three panels stack vertically in the same order.

## Staff decision options

| Decision | Inputs (all fixed choices) | Meaning |
|---|---|---|
| Approve | — | Staff accept the route and resource as suggested |
| Edit | New route (3 options) and/or new resource (garage's resource list) | Staff override the suggestion |
| Reject | Reason: `WRONG_SYSTEM`, `MISSED_SAFETY_ISSUE`, `NOT_ENOUGH_INFORMATION`, `NOT_A_VEHICLE_ISSUE`, `OTHER` | Sheet not usable; staff handle manually |

## API additions

- `GET /` — the page. `GET /static/…` — its CSS and JS files.
- `GET /review-options` — routes, resources and rejection reasons for the dropdowns (single source of truth: the server's enums and resource table).
- `POST /reviews` — record a decision. Body: `request_id`, `decision`, optional `final_route`, `final_resource`, `rejection_reason`. Strict schema (`extra="forbid"`), all values from fixed lists.
  - `404` if the `request_id` was never issued (no fabricated records); `409` if already reviewed; `422` if the combination is invalid (e.g. Reject without a reason).
  - Rate-limited like `/intake`.

To check a review against the original suggestion, the server keeps a small
**in-memory registry of issued sheets** — request ID → route, resources, reason
codes, model ID, time issued — with **no description or extracted text**, bounded
in size and age.

## Review record (what is stored)

Appended as one JSON line to `data/reviews.jsonl` (gitignored):

| Field | Example | Why |
|---|---|---|
| `review_id`, `request_id` | UUIDs | Link to the audit log line for that intake |
| `ts` | ISO time | When the decision was made |
| `decision` | `EDITED` | Override rate |
| `original_route` / `final_route` | `ROUTINE_DIAGNOSTIC` → `URGENT_MANUAL_REVIEW` | Where staff disagreed with the system |
| `route_changed`, `resource_changed` | `true` / `false` | Quick analysis |
| `rejection_reason` | `MISSED_SAFETY_ISSUE` | Why the system was wrong |
| `original_reason_codes`, `ai_used`, `model_id` | … | Which path produced the suggestion |

Not stored: description, extracted text, staff identity, free-text notes, client
address. This is the data a future **shadow-mode pilot** (001 rollout plan) would
need: how often staff override the system, in which direction, and why.

## Security notes

- **Model output and customer text are untrusted when displayed** (OWASP LLM05,
  improper output handling): all dynamic content is inserted with `textContent`,
  never `innerHTML`, so text like `<script>` is shown, not executed.
- **Content-Security-Policy** `default-src 'self'; script-src 'self'; style-src 'self';
  frame-ancestors 'none'` — no inline scripts, no third-party resources, page cannot
  be embedded in another site. Plus `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`.
- No cookies, no local storage of descriptions; reloading the page clears everything.

## Accessibility (NFR-10)

- Every input has a visible `<label>`; warning lights grouped in a `<fieldset>` with `<legend>`.
- Route shown as **text and icon**, never colour alone; colour contrast at least WCAG AA.
- Results region uses `aria-live="polite"` so screen readers announce the new sheet; focus moves to the sheet heading after submission.
- Fully keyboard-operable (native buttons, radios and selects; visible focus outline).
- Errors are shown next to the field and announced.
- Checked manually (keyboard-only walkthrough; browser accessibility audit) — no automated accessibility testing in the PoC.

## Testing plan

- Automated (pytest): page and static files served with the security headers;
  `/review-options` matches the server's enums; `/reviews` happy paths and every
  error (404, 409, 422, extra fields); stored record contains no description text or
  synthetic PII; reviews rate-limited.
- Manual (student, with screenshots): the three routes end to end in a browser,
  each decision type, keyboard-only use, a `<script>` description rendered as text.
