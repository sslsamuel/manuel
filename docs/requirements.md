# Requirements — Manuel AI V1

Version 1.0, 2026-12-24. IDs are referenced from `tasks.md`/issues, tests and the
evaluation. Priority uses MoSCoW. "Verified by" is filled in as tests are written.

## Functional requirements

| ID | Requirement | Priority | Verified by |
|---|---|---|---|
| FR-01 | Accept vehicle make and model (required), year, mileage and warning lights (optional) and a free-text symptom description. | M | `tests/test_schemas.py` |
| FR-02 | Validate input with strict types, length and range limits; reject unexpected fields with a sanitised 422 error. | M | `tests/test_schemas.py`, `tests/test_api.py` |
| FR-03 | Run deterministic red-flag screening before any AI call; a match returns `URGENT_MANUAL_REVIEW` and the model is not called. | M | `tests/test_safety.py`, `tests/test_pipeline.py` |
| FR-04 | Redact obvious PII (e.g. emails, UK phone numbers, UK registration plates, postcodes) from free text before any external model call. | M | `tests/test_pii.py`, `tests/test_pipeline.py`, evaluation case PII-01 (D-028) |
| FR-05 | Extract supported vehicle systems, symptoms, warning indicators, missing-information questions, a staff summary and ambiguity/unsupported flags using a real LLM through a replaceable adapter. | M | `tests/test_pipeline.py` (mock); real run `docs/evidence/real-model-smoke-2026-12-24-run3-prompt-v2.json` |
| FR-06 | Validate model output against a constrained schema; malformed, unsupported or failed responses result in abstention (`MORE_INFORMATION_NEEDED`) with a reason code. | M | `tests/test_extraction.py`, `tests/test_pipeline.py` |
| FR-07 | Apply a deterministic completeness gate: no supported system, ambiguity, contradiction or unsupported content leads to `MORE_INFORMATION_NEEDED`. | M | `tests/test_pipeline.py` |
| FR-08 | Map supported systems to provisional workshop resources using deterministic code only. | M | `tests/test_pipeline.py` |
| FR-09 | Return a preparation sheet with extracted information, route, provisional resource, reason codes, missing questions, limitations and `human_approval_required: true`. | M | `tests/test_api.py` |
| FR-10 | Provide a minimal staff interface to approve, edit or reject a sheet and record non-identifying review metadata. No booking is created. | S | `tests/test_review.py` (valid/invalid decisions, metadata-only records, one decision per case, CSP values); `docs/evidence/staff-review-flow-2026-12-28.md`; D-018–D-020 |
| FR-11 | Preserve the Assessment 001 keyword prototype as a runnable V0 baseline. | M | `tests/test_v0_baseline.py` |
| FR-12 | Provide a reproducible evaluation over a synthetic case set comparing V0 and V1 on shared applicable cases. | M | `scripts/evaluate.py`, `tests/test_evaluate.py`, `eval/cases.jsonl`; mock run `docs/evidence/evaluation-2027-01-02-mock.md`; real run (pending); D-027 |
| FR-13 | When a description is unclear, offer the customer up to 3 optional follow-up questions (one round); the answers pass the same safety rules, redaction, output validation and gates before the sheet is updated. Questions asking for personal details are never shown. | S | `tests/test_follow_up.py`; real run `docs/evidence/real-model-follow-up-2026-12-29.json`; D-023 |
| FR-14 | Record a safety incident (metadata only) when staff raise a routine or more-information case to urgent; Reject means the garage declines the case, with fixed decline reasons. | S | `tests/test_incidents.py`; D-024, D-025 |
| FR-15 | Protect every staff route with a password from the environment (fail closed if missing or weak); limit failed sign-in attempts and log refusals without credentials. | S | `tests/test_staff_auth.py`; D-026 |

## Non-functional requirements

| ID | Requirement | Priority | Verified by |
|---|---|---|---|
| NFR-01 | Data minimisation: no identity/contact fields in the API; raw descriptions are not persisted by default; logs contain only request ID, route, reason codes, model version and timing. | M | `tests/test_logging.py`, `tests/test_schemas.py`; `docs/evidence/audit-log-sample-2026-12-24.txt` |
| NFR-02 | Untrusted input: user text is passed to the model as delimited data separate from instructions; routing decisions never depend on model free text. | M | `tests/test_pipeline.py`, `tests/test_prompt_injection.py`, `tests/test_text.py`; `docs/evidence/prompt-injection-before-after-2026-12-24.txt` |
| NFR-03 | Secrets are loaded from environment variables only and never appear in responses, logs or the repository. | M | `tests/test_security_controls.py` (adapter hides SDK errors, 500 without key, repo secret scan), `tests/test_config.py`, `tests/test_provider_failures.py` (failure type logged, message never) |
| NFR-04 | Abuse resistance: request body size limit, simple per-client rate limit, provider timeout and bounded retries. | M | `tests/test_security_controls.py` (413, 429, timeout/retry config); `docs/evidence/abuse-controls-demo-2026-12-24.txt` |
| NFR-05 | Errors returned to clients are sanitised (no stack traces, provider messages or keys). | M | `tests/test_api.py` (422 without echo), `tests/test_security_controls.py` (generic 500, 404) |
| NFR-06 | Testability: the AI provider is injectable and mocked in automated tests; deterministic core modules make no network calls. | M | `tests/conftest.py` (mock injected) |
| NFR-07 | Replaceability: switching provider requires a new adapter only, not changes to routing logic. | S | |
| NFR-08 | Transparency: every sheet states its limitations and the reason codes that produced the route. | M | |
| NFR-09 | Cost: PoC runs at £0 (free-tier model, bounded number of real calls). | S | Token counts logged per call (`tests/test_provider_failures.py`, D-022); `docs/evidence/provider-check-2027-01-02.txt`; evaluation totals (pending) |
| NFR-10 | Accessibility: review page uses semantic HTML, labelled controls and is keyboard-operable. | S | `tests/test_review.py::test_customer_form_fields_are_labelled`, no inline scripts/styles; manual keyboard check (pending) |
| NFR-11 | Reproducibility: documented setup (`uv sync`), tests runnable with one command. | M | |
