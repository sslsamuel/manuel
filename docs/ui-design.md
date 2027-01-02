# UI design — customer intake page and staff review page (FR-10, NFR-10)

_v3, 2026-12-29 (customer follow-up questions, D-023). v2: 2026-12-28. v1 (2026-12-24, one combined page) is in the git history of PR #30._

## Changes in v3 (2026-12-29, issue #35)

| # | v2 | v3 | Reason |
|---|---|---|---|
| 1 | Customer sees only an acknowledgement | When the description was unclear, the acknowledgement also shows **up to 3 optional questions**, each with its own box (≤300 characters), plus **Send answers** and **Skip** | 001 aim: ask the customer for missing details instead of staff phoning them (D-023) |
| 2 | — | Hint under the questions: answer in English, no names or contact details. The description hint also asks for English | Safety rules and staff checks work in English only (D-023) |
| 3 | Staff see "Systems" | Staff see **"AI's suggested primary system"** and **"Other systems"** | 001 showed one main system (G5); prompt v3 lists the most relevant system first |
| 4 | — | Staff case view: **"Customer's follow-up answers"** (question → answer, "Not answered"), or a note that questions were offered but not answered yet; queue shows **"Answered follow-up"** | Staff must see exactly what the customer was asked and said |


## Changes from v1 (student design review, 2026-12-28)

| # | v1 | v2 | Reason |
|---|---|---|---|
| 1 | One combined page for customer and staff | **Two pages:** customer form (`/`) and staff review (`/staff`) | Customers and staff are different people at different times; a shared page is not realistic (D-018) |
| 2 | `POST /intake` returned the full preparation sheet | Returns an **acknowledgement only** (reference number, safety notice); staff fetch the sheet separately | Even if hidden by the page, the route and AI output would be visible to customers via browser tools. Unreviewed output must not reach the public (D-018) |
| 3 | No stored cases | **In-memory review queue**, deleted on decision or after 24 hours | Staff need to open a case after the customer has gone (D-019) |
| 4 | Staff would see the redacted description | Staff see the **original** description, plus **what the AI received** | Redaction protects against disclosure to the external AI provider; the garage is the organisation the customer is contacting and staff need the full text (D-019) |
| 5 | Time estimate dropped | **Standard initial assessment slot** from the garage's fixed table, editable by staff | "Better first-time allocation" was a 001 aim. A *predicted* repair time is not justifiable without outcome data; a garage-defined standard slot is (D-020) |
| 6 | Edit = route/resource | Edit = route, resource, **slot**, **corrected vehicle systems** | Corrected systems are labelled examples for future improvement (001 "validated feedback loop") (D-020) |
| 7 | — | Customer is told AI assists staff, but never sees the route or AI output | Transparency without exposing unreviewed results (D-018) |

## Changes after v3 (2027-01-02, D-022)

| # | Before | Now | Reason |
|---|---|---|---|
| 1 | AI failures shown only as a reason code | **Banner** on the case: "AI unavailable: *reason*. This case was not analysed; read the description and handle it manually." Queue marker **"AI unavailable"** | Staff must see at once that nothing AI-generated is available, and why |
| 2 | Send button gave no feedback during a slow AI call | **"Sending… this can take up to a minute"** | The page looked frozen during timeouts (up to ~41 s) |
| 3 | Follow-up answer matching a safety rule showed "AI not used" and "Not sent to the AI" | **"Why this route"** adds "Found in the customer's follow-up answer"; **"AI involvement"** says the AI did not make this decision but the description was sent earlier to write the questions; **"What the AI received"** keeps the first step's text and says the answers were not sent | The old text was untrue for the case as a whole (student's manual test) |

## Starting point: Assessment 001 slide 5

The 001 slide showed an *illustrative* three-panel flow: customer intake → structured
extraction → garage prep sheet (with "model confidence: advisory only", "initial slot:
45 minutes", "evidence: text + mileage + MOT context", Approve and "Edit / reject").

| # | Change from 001 | Reason |
|---|---|---|
| 1 | Urgent cases show **"AI not used — safety rule matched"** instead of AI output | Red flags bypass the model (D-006) |
| 2 | "Model confidence" replaced by **reason codes in plain English** | Self-reported model confidence is not calibrated (D-005) |
| 3 | "Initial slot" kept as a **garage-defined standard assessment slot**, not a prediction | D-020 |
| 4 | "Evidence: MOT context" removed | DVSA deferred (D-003) |
| 5 | Bay + skill merged into **provisional resource (garage's fixed table)** | Deterministic mapping (FR-08); makes clear the AI did not choose it |
| 6 | Separate **Approve / Edit / Reject** with fixed choices, no free-text notes | Analysable records; free text is where personal data leaks (D-013) |
| 7 | Privacy hint, AI-use notice, "what the AI received", **"No booking has been made"** | Minimisation and transparency (FR-04, NFR-08) |
| 8 | AI content labelled **"AI-extracted — check with the customer"** | Not a diagnosis |

## Page 1 — customer intake (`/`)

```
┌───────────────────────────────────────────────────────────────┐
│ Tell us about your vehicle         (demo · synthetic data only)│
├───────────────────────────────────────────────────────────────┤
│ Make*  [        ]   Model*  [        ]                         │
│ Year   [        ]   Mileage [        ]                         │
│ Warning lights (tick any that are on)                          │
│ ☐ Engine management ☐ Brake ☐ ABS ☐ Oil pressure ☐ Coolant …  │
│ What's the problem?*                                           │
│ ┌───────────────────────────────────────────────────────────┐ │
│ └───────────────────────────────────────────────────────────┘ │
│ 0 / 1000 · Please don't include names or contact details.      │
│                                                                │
│ ⓘ How we use this: your description is checked by automated    │
│   rules and an AI service (with contact details removed) to    │
│   help our staff prepare. A member of staff reviews every      │
│   request. Nothing is booked automatically.                    │
│ [ Send ]                                                       │
├───────────────────────────────────────────────────────────────┤
│ ✓ Thanks — we've received your request.                        │
│   Reference: 3f2a…  A member of staff will review it.          │
│   ⚠ If you think your vehicle may be unsafe, don't drive it —  │
│     call the garage.                                           │
└───────────────────────────────────────────────────────────────┘
```

The customer never sees the route, reason codes, resource or AI output.

## Page 2 — staff review (`/staff`)

```
┌──────────────────────────┬──────────────────────────────────────────────────────┐
│ REVIEW QUEUE  [Refresh]  │ CASE 3f2a… · Ford Focus 2017 · 82,000 mi              │
│                          │ ┌──────────────────────────────────────────────────┐ │
│ ⚠ URGENT  Ford Focus     │ │ ⚠ URGENT MANUAL REVIEW  (text + icon)            │ │
│   10:42                  │ └──────────────────────────────────────────────────┘ │
│ ● ROUTINE Kia Ceed       │ Why: • Safety rule: braking impairment               │
│   10:31                  │                                                      │
│ ? MORE INFO Vauxhall …   │ Customer's description                               │
│   10:15                  │  "The brake pedal feels spongy, call me on 07700…"   │
│                          │ ▸ What the AI received  (or: "Not sent to AI —       │
│ Urgent first, then       │   safety rule matched")                              │
│ oldest first.            │                                                      │
│ Cases are deleted after  │ ⓘ AI-extracted — check with the customer             │
│ a decision or 24 hours.  │   Systems · Symptoms · Warning lights · Summary      │
│                          │                                                      │
│                          │ Provisional resource (garage's fixed table)          │
│                          │ Standard assessment slot: 60 min (not a repair       │
│                          │ estimate)                                            │
│                          │ Ask the customer: • …                                │
│                          │ Limitations · No booking has been made.              │
│                          │ ── STAFF DECISION ────────────────────────────────── │
│                          │ ( ) Approve                                          │
│                          │ ( ) Edit → route [▼] resource [▼] slot [▼]           │
│                          │            corrected systems ☐ Brakes ☐ …            │
│                          │ ( ) Reject → reason [▼]                              │
│                          │ [ Record decision ]                                  │
└──────────────────────────┴──────────────────────────────────────────────────────┘
```

## Staff decision options

| Decision | Inputs (fixed choices only) |
|---|---|
| Approve | — |
| Edit | Any of: route (3), resource (garage list), slot (30/60/90/120 min), corrected systems (supported systems). Downgrading an urgent case is allowed and recorded. **Raising a routine or more-information case to urgent records a safety incident** (D-024); the page asks staff to tick the systems involved |
| Reject (garage declines the case) | Reason: `NOT_A_VEHICLE_ISSUE`, `SERVICE_NOT_OFFERED`, `DUPLICATE`, `SUSPECTED_ABUSE`, `OTHER` (D-025). Errors in the sheet are corrected with Edit, not Reject |

One decision per case: a second decision on the same case is refused (`409`) — covers
double-clicks and two staff members acting on the same case.

## API

| Endpoint | Who | Returns |
|---|---|---|
| `GET /` , `GET /staff`, `/static/…` | Browser | The two pages and their CSS/JS |
| `POST /intake` | Customer | `201` acknowledgement: reference, status, safety notice, `follow_up_questions` (empty unless the description was unclear). Rate-limited |
| `POST /intake/{reference}/follow-up` | Customer | `{"answers": [...]}`, one entry per question (`null` = not answered). `201` received. `404` unknown/expired, `409` already answered / already reviewed / no questions, `422` invalid. Shares the intake rate limit |
| `GET /staff/queue` | Staff | Pending cases: reference, time, route, make/model. No text |
| `GET /staff/cases/{reference}` | Staff | Preparation sheet + original description + text sent to AI |
| `POST /staff/cases/{reference}/review` | Staff | `201` review record. `404` unknown/expired, `409` already decided, `422` invalid. Rate-limited |
| `GET /options` | Both | Warning lights, routes, resources, slots, systems, rejection reasons, plain-English reason texts (single source of truth) |

## Data held and retention

| Data | Where | Retention |
|---|---|---|
| Pending case: sheet + original description + AI-sent text + follow-up questions and answers | **Server memory only** | Deleted on decision, after 24 h, or when the queue limit (200) is exceeded (oldest first); lost on restart |
| Review record (no text, see below) | `data/reviews.jsonl` (gitignored) | Kept for analysis |
| Safety incident record (no text, D-024) | `data/incidents.jsonl` (gitignored) | Kept for analysis |
| Audit log (metadata only) | stdout | Per hosting setup |

Review record fields: `review_id`, `request_id`, `ts`, `decision`, `original_route`,
`final_route`, `route_changed`, `resource_changed`, `slot_changed`,
`corrected_systems`, `systems_corrected`, `rejection_reason`, `original_reason_codes`,
`ai_used`, `model_id`, `follow_up_answered`, `safety_escalation`. Not stored: description, extracted text, staff identity, notes,
client address. This is the data a **shadow-mode pilot** would need: override rate,
direction and reasons, plus corrected systems as labelled examples.

## Security notes

- **Staff sign-in (D-026):** every `/staff` route needs HTTP Basic sign-in (username `staff`,
  one shared password from `.env`, at least 16 characters, not a placeholder). Without a usable
  password the staff routes answer `503` (fail closed) while the customer page keeps working.
  10 failed attempts per client in 5 minutes lock sign-in for that client; failures are logged
  without credentials or addresses. There is no login page, no user accounts and no per-user
  audit trail: **per-user accounts over HTTPS remain the first requirement before real use**.
  The server listens on 127.0.0.1 only.
- **Untrusted text is displayed safely** (OWASP LLM05): customer text and model output are
  inserted with `textContent`, never `innerHTML`.
- **Headers on every response:** `Content-Security-Policy: default-src 'self'; script-src
  'self'; style-src 'self'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`.
- No cookies or browser storage of descriptions.
- **Generated API docs off** (`/docs`, `/redoc`, `/openapi.json` return 404): the CSP above blocks the CDN and inline scripts Swagger UI and ReDoc need, the pages don't use them, and turning them off stops the app publishing its API schema (#37).

## Accessibility (NFR-10)

Visible labels on every input; warning lights and systems in `<fieldset>`/`<legend>`;
route shown as text + icon, never colour alone; `aria-live` announcements for results and
errors; focus moves to the new content; native controls only, fully keyboard-operable;
visible focus outline. Checked manually (keyboard-only walkthrough, browser audit).

## Testing plan

Automated: pages/static files served with security headers; `/intake` returns no route or
AI output; queue ordering and expiry; case view; every review path and error (404, 409,
422 combinations, extra fields); review record and logs contain no description or
synthetic PII; staff writes rate-limited. Manual (student, screenshots): each route end
to end in a browser, each decision type, keyboard-only use, `<script>` shown as text.
