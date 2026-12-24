# Requirements — Manuel AI V1

Version 1.0, 2026-12-24. IDs are referenced from `tasks.md`/issues, tests and the
evaluation. Priority uses MoSCoW. "Verified by" is filled in as tests are written.

## Functional requirements

| ID | Requirement | Priority | Verified by |
|---|---|---|---|
| FR-01 | Accept vehicle make and model (required), year, mileage and warning lights (optional) and a free-text symptom description. | M | |
| FR-02 | Validate input with strict types, length and range limits; reject unexpected fields with a sanitised 422 error. | M | |
| FR-03 | Run deterministic red-flag screening before any AI call; a match returns `URGENT_MANUAL_REVIEW` and the model is not called. | M | |
| FR-04 | Redact obvious PII (e.g. emails, UK phone numbers, UK registration plates, postcodes) from free text before any external model call. | M | |
| FR-05 | Extract supported vehicle systems, symptoms, warning indicators, missing-information questions, a staff summary and ambiguity/unsupported flags using a real LLM through a replaceable adapter. | M | |
| FR-06 | Validate model output against a constrained schema; malformed, unsupported or failed responses result in abstention (`MORE_INFORMATION_NEEDED`) with a reason code. | M | |
| FR-07 | Apply a deterministic completeness gate: no supported system, ambiguity, contradiction or unsupported content leads to `MORE_INFORMATION_NEEDED`. | M | |
| FR-08 | Map supported systems to provisional workshop resources using deterministic code only. | M | |
| FR-09 | Return a preparation sheet with extracted information, route, provisional resource, reason codes, missing questions, limitations and `human_approval_required: true`. | M | |
| FR-10 | Provide a minimal staff interface to approve, edit or reject a sheet and record non-identifying review metadata. No booking is created. | S | |
| FR-11 | Preserve the Assessment 001 keyword prototype as a runnable V0 baseline. | M | `tests/test_v0_baseline.py` |
| FR-12 | Provide a reproducible evaluation over a synthetic case set comparing V0 and V1 on shared applicable cases. | M | |

## Non-functional requirements

| ID | Requirement | Priority | Verified by |
|---|---|---|---|
| NFR-01 | Data minimisation: no identity/contact fields in the API; raw descriptions are not persisted by default; logs contain only request ID, route, reason codes, model version and timing. | M | |
| NFR-02 | Untrusted input: user text is passed to the model as delimited data separate from instructions; routing decisions never depend on model free text. | M | |
| NFR-03 | Secrets are loaded from environment variables only and never appear in responses, logs or the repository. | M | |
| NFR-04 | Abuse resistance: request body size limit, simple per-client rate limit, provider timeout and bounded retries. | M | |
| NFR-05 | Errors returned to clients are sanitised (no stack traces, provider messages or keys). | M | |
| NFR-06 | Testability: the AI provider is injectable and mocked in automated tests; deterministic core modules make no network calls. | M | |
| NFR-07 | Replaceability: switching provider requires a new adapter only, not changes to routing logic. | S | |
| NFR-08 | Transparency: every sheet states its limitations and the reason codes that produced the route. | M | |
| NFR-09 | Cost: PoC runs at £0 (free-tier model, bounded number of real calls). | S | |
| NFR-10 | Accessibility: review page uses semantic HTML, labelled controls and is keyboard-operable. | S | |
| NFR-11 | Reproducibility: documented setup (`uv sync`), tests runnable with one command. | M | |
