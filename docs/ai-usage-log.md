# AI usage log

Two kinds of AI are distinguished:

- **Product AI** — the LLM that is part of Manuel AI (Gemini extraction adapter).
- **Development AI** — AI assistants used to help build and document the project.

The student reviews, tests and takes responsibility for every change.

| Date | Tool / model | Kind | Purpose | Material used | Validation | Changes made |
|---|---|---|---|---|---|---|
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Read the 002 brief, 001 slides/notes and feedback; propose plan | Brief PDF, 001 pptx text and slide images, 001 feedback | Plan reviewed and adjusted by student (DVSA question, provider choice, task tracking) | None (planning only) |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Project setup: `pyproject.toml`, `.gitignore`, V0 reconstruction, requirements, scope, user stories, design-decision log | 001 slides 15–16 for V0 | V0 demo re-run: 3/3 checks passed; `pytest` 4 passed | Files listed in commit history |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Checked DVSA MOT History API access | DVSA documentation website | Registration page read directly: registration closed | D-003 recorded |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Created GitHub milestones (5 sprints), labels and 22 issues from `docs/tasks.md` using `gh` | `docs/tasks.md`, `docs/requirements.md` | Issue list checked on GitHub; #1–#3 closed with commit refs | `docs/tasks.md` now points to issues |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Implemented Sprint 2 core: schemas, safety screen, PII redaction, adapter interface, mock, Gemini adapter, output validation, gates, pipeline, `POST /intake`, 104 tests | Requirements FR-01..FR-09, NFR-01..NFR-07 | `pytest`: 104 passed. Mutation check: disabling the safety screen, redaction, `extra="forbid"` or error sanitisation each made tests fail | Commits d394fd8..9acf586 |
| 2026-12-24 | Gemini `gemini-2.5-flash` via AI Studio API | Product | Real-model smoke run 1 (5 synthetic cases) | Synthetic cases in `scripts/smoke_real_model.py` | All 5 abstained with `PROVIDER_ERROR`; cause: model retired for new users (HTTP 404) | D-010: model changed |
| 2026-12-24 | Gemini `gemini-3.5-flash-lite` via AI Studio API | Product | Real-model smoke run 2, prompt v1 | Same 5 synthetic cases | Extraction schema-valid 5/5; vague and injection cases over-escalated | D-009: prompt revised |
| 2026-12-24 | Gemini `gemini-3.5-flash-lite` via AI Studio API | Product | Real-model smoke run 3, prompt v2 | Same 5 synthetic cases | All 5 routed as intended; PII redacted before sending (S5) | Evidence saved in `docs/evidence/` |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | CI workflow, PR template, reproducible mutation-check script (#23) | Earlier ad-hoc mutation check | Mutation check: 6/6 caught, clean suite 104 passed; CI result visible on the PR | PR for #23 |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Removed mock provider mode from the app; moved fake to `tests/fakes.py` (#25), following the student's review question | `app/main.py`, `app/config.py` | `pytest`: 110 passed; mutation check 6/6; one real request through the app routed as expected | D-012 |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Allowlisted metadata-only audit logging (#15) and lowercase plate detection (#8 follow-up, raised by student) | `app/main.py`, `app/pii.py` | `pytest`: 120 passed; mutation check 8/8; real-run log sample: 0 sensitive matches | D-013, D-014 |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Body size limit, rate limiting, catch-all error handler, secret non-disclosure tests, repo secret scan, `python -m app` entry point (#16) | `app/main.py`, `app/llm/gemini.py`, FastAPI `max_body_size` docs | `pytest`: 137 passed; mutation check 12/12; secret scan detected a planted key-shaped string; curl demo against real server | D-015 |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Replaced format-based secret scan with exact-value backstop; enabled GitHub secret scanning + push protection (student identified the wrong key-format assumption) | `tests/test_security_controls.py` | Planted-value probe failed then passed; 137 passed | D-016 |
| 2026-12-24 | Claude Code (Anthropic, Claude Opus 5.5) | Development | Prompt-injection test suite written test-first (#17); Unicode normalisation fix for the weaknesses it found | `app/llm/prompt.py`, `app/safety.py`, OWASP LLM01 | Before: 4 failed / 30 passed; after: all pass; full suite 181 passed; mutation check 13/13 | D-017 |
