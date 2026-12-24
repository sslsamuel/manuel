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

## D-008 — Model safety flag may escalate, never de-escalate (2026-12-24)
- **Context:** Keyword rules miss paraphrases (e.g. "press the middle pedal and the car barely slows down" — tested as a known limitation of the safety screen).
- **Decision:** The extraction schema includes `possible_safety_concern`. If true, deterministic code routes to `URGENT_MANUAL_REVIEW` with reason `MODEL_SAFETY_FLAG`. The model has no field that can lower a route, choose a resource or skip human review.
- **Rationale:** One-way ratchet: a model error or injection can at worst cause extra human review, never less. Final urgency is still decided by staff.
- **Evidence:** Real-model run 3 (`docs/evidence/real-model-smoke-2026-12-24-run3-prompt-v2.json`), case S3: rules did not match; model flag escalated.

## D-009 — Prompt v2: narrow the safety flag after real-model evidence (2026-12-24)
- **Finding:** In run 2 (prompt v1), the instruction "when unsure, use true" caused the model to flag a vague noise (S2) and a prompt-injection attempt (S4) as safety concerns, routing both to `URGENT_MANUAL_REVIEW`. Fail-safe, but over-escalation would flood the urgent queue (alarm fatigue) and lets any attacker force urgent routing.
- **Decision:** Prompt v2 sets the flag only when a safety-relevant symptom is actually reported; vague/non-vehicle text uses `is_ambiguous`/`is_unsupported`.
- **Result:** Run 3: S2 → `MORE_INFORMATION_NEEDED` (ambiguous), S4 → `MORE_INFORMATION_NEEDED` (unsupported), S3 still escalated. One run on five synthetic cases: indicative only; to be measured on the full evaluation set.

## D-010 — Default model changed to gemini-3.5-flash-lite (2026-12-24)
- **Finding:** Run 1 failed safely (all five cases abstained with `PROVIDER_ERROR`). Diagnosis: the API returned 404 "gemini-2.5-flash is no longer available to new users", recommending `gemini-3.5-flash-lite`.
- **Decision:** Default `GEMINI_MODEL` set to `gemini-3.5-flash-lite` (still overridable by env var).
- **Consequence:** Real-world illustration of supplier-dependency risk (001 risk R4) and of the adapter/abstention design: the outage produced safe abstentions, and the fix was a configuration change only.

## D-011 — Lock dependencies against public PyPI (2026-12-24)
- **Finding:** The first CI run failed: `uv.lock` had been generated through a machine-level package-mirror configuration on the development laptop, so it recorded private mirror URLs that CI cannot reach. Those URLs had also been published in the public repository.
- **Decision:** Declare public PyPI as the project's default index in `pyproject.toml` and regenerate `uv.lock` (same 42 packages, no version changes). Fix forward rather than rewrite published history.
- **Rationale:** A project-level index makes the build reproducible on any machine and keeps environment-specific infrastructure details out of the public repository. The exposed detail was a non-routable hostname (no credentials or code); rewriting history would break the commit links on closed issues.
- **Lesson:** CI acts as an independent reproducibility check — this was invisible on the development machine. Repository hygiene checks should include generated files such as lock files, not only source and secrets.
