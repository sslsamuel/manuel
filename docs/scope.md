# Scope — Manuel AI V1 proof of concept

_Frozen 2026-12-24. Changes after this date are recorded in `design-decisions.md`._

## Aim

Show that a bounded hybrid pipeline (deterministic safety rules + a real LLM
for structured extraction + deterministic routing + mandatory human review) can
turn a customer's everyday description of a vehicle problem into a reviewable
workshop preparation sheet, safely and with evidence.

## What Manuel AI is not

Not an automated mechanic, fault-diagnosis system, roadworthiness assessor or
autonomous booking system. All outputs are provisional; a garage employee must
approve, edit or reject them. Absence of a safety-rule match does not establish
that a vehicle is safe.

## In scope (V1)

- Intake of make/model, optional year/mileage/warning lights, free-text symptoms.
- Strict input validation (types, lengths, ranges, unknown fields rejected).
- Deterministic red-flag screening **before** any AI call (bypasses the model).
- Obvious-PII redaction before any external model call.
- Real LLM extraction (Gemini, free tier) via a replaceable adapter, with
  schema-validated output and safe abstention.
- Completeness gate and deterministic system-to-resource mapping.
- Preparation sheet with route, reason codes, missing questions, limitations,
  `human_approval_required: true`.
- Minimal staff review page (approve / edit / reject) with non-identifying records.
- Three evidenced security/privacy controls; synthetic evaluation set; V0 vs V1.

## Routes

| Route | Meaning |
|---|---|
| `URGENT_MANUAL_REVIEW` | A deterministic red-flag rule matched. Model not called. |
| `ROUTINE_DIAGNOSTIC` | Supported system(s) extracted with enough information. Provisional only. |
| `MORE_INFORMATION_NEEDED` | Insufficient, ambiguous, contradictory, unsupported input, or model/provider failure (abstain). |

## Out of scope / deferred

Live DVSA MOT History integration (see D-003), predictive ML, user accounts and
per-user authentication (the PoC has one shared staff password only, D-026),
payments, real bookings/scheduling, complex frontend, production infrastructure,
real customer or employer data.

## Baselines

- **V0** — Assessment 001 keyword prototype, reconstructed from slides 15–16 (`v0_baseline/`).
- **V1** — hybrid AI PoC (this build).
