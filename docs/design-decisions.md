# Design decisions log

Lightweight decision records. Each entry: context, decision, rationale,
consequences. Newest last. Changes relative to the Assessment 001 design are
marked **[iteration from 001]**.

## D-001 — Python, FastAPI, Pydantic, pytest (2026-12-24)
- **Context:** 001 prototype was plain Python; 001 resources slide listed Python/FastAPI.
- **Decision:** FastAPI + Pydantic v2 for the API and schemas, pytest for tests, `uv` for environment management, minimal HTML/JS for the review page.
- **Rationale:** Pydantic gives strict schemas (`extra="forbid"`, length/range constraints) for both input and model output in one library; FastAPI generates OpenAPI docs useful as evidence; minimal dependencies.
- **Consequences:** Python 3.15.2 (latest stable via `uv`, 2026-12-24); all dependencies installed cleanly.

## D-002 — Reconstruct V0 rather than fabricate history (2026-12-24)
- **Context:** The original 001 script `manuel_ai_prototype_demo.py` was not retained.
- **Decision:** Reconstruct it in `v0_baseline/` from slide 15 (code) and slide 16 (three cases), clearly labelled as a reconstruction; term dictionaries not shown on slides were reconstructed minimally.
- **Consequences:** V0 reproduces the 3/3 routes shown in 001. Not modified further, so it remains a fair baseline.

## D-003 — Defer live DVSA MOT History integration **[iteration from 001]** (2026-12-24)
- **Context:** The 001 architecture included a DVSA enrichment step.
- **Finding:** On 2026-12-24 the MOT History API registration page stated "You cannot currently register for the MOT history API" (https://documentation.history.mot.api.gov.uk/mot-history-api/register/).
- **Decision:** Defer live DVSA integration. Keep DVSA as context only, as 001 already stated it provides no confirmed repair outcomes.
- **Rationale:** Access is unavailable; a vehicle registration lookup would also introduce data that can be personal data when linked to a keeper, widening the privacy scope of a PoC that uses synthetic data only.
- **Consequences:** Listed as a future step. An optional offline enrichment stub with synthetic data may be added if time allows.

## D-004 — Gemini via Google AI Studio free tier for extraction (2026-12-24)
- **Context:** Need a real LLM at no cost, with structured (JSON-schema) output.
- **Decision:** Google Gemini through an AI Studio API key, behind a provider-agnostic adapter interface; `google-genai` SDK; model ID configurable via environment variable.
- **Rationale:** £0 cost; supports schema-constrained JSON output; the adapter preserves the 001 "buy, keep replaceable" decision.
- **Consequences / risk:** Free-tier terms may allow the provider to use submitted content to improve services; acceptable only because inputs are synthetic and PII is redacted before sending. This is discussed in the privacy evaluation. Free-tier quotas limit the number of real evaluation calls.

## D-005 — Replace "confidence gate" with schema + completeness gate **[iteration from 001]** (2026-12-24)
- **Context:** 001 proposed a confidence gate that abstains when uncertain.
- **Decision:** Do not use the model's self-reported confidence as a probability. Abstention is triggered by deterministic checks: schema-invalid output, no supported system, ambiguity/contradiction/unsupported flags, or provider failure.
- **Rationale:** LLM self-reported confidence is not calibrated; deterministic gates are testable and explainable.

## D-006 — Urgent cases bypass the model entirely **[iteration from 001]** (2026-12-24)
- **Context:** The 001 walkthrough mock-up (slide 5) showed AI extraction on an urgent braking case.
- **Decision:** If a red-flag rule matches, return `URGENT_MANUAL_REVIEW` immediately without calling the model.
- **Rationale:** Safety escalation must not depend on model availability or behaviour; also avoids sending data externally when it is not needed (minimisation).

## D-007 — Security evaluation frameworks (2026-12-24)
- **Decision:** Structure the three security examples using the OWASP Top 10 for LLM Applications (prompt injection, sensitive information disclosure, unbounded consumption) and score with the 001 5×5 likelihood × impact matrix and DSIT AI Risk Management Toolkit lifecycle used in 001.
- **Rationale:** Rubric A-band requires referenced evaluative frameworks; continuity with 001 risk register (R3, R4).
- **Note:** Citations to be verified by the student before use in the report.
