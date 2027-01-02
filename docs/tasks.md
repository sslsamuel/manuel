# Task backlog

**Live tracking has moved to GitHub Issues** (2026-12-24): one issue per task,
one milestone per sprint, labels by area. Task `T-nn` is issue `#nn`.
This file is the original seed backlog and is kept for traceability.

## Sprint 1 — Foundations (24–25 Dec)
- [x] T-01 (#1) Python env (uv, 3.15.2), `pyproject.toml`, `.gitignore` — NFR-11, NFR-03
- [x] T-02 (#2) Reconstruct V0 baseline + regression tests — FR-11
- [x] T-03 (#3) Scope, requirements, user stories, design-decision log, AI-usage log
- [ ] T-04 (#4) `.env.example` with placeholders — NFR-03
- [ ] T-05 (#5) README with setup instructions — NFR-11

## Sprint 2 — Core pipeline (26–28 Dec)
- [ ] T-06 (#6) Input schema (strict, bounded, no identity fields) + tests — FR-01, FR-02, NFR-01
- [ ] T-07 (#7) Deterministic safety screen + tests (incl. paraphrases, negations noted as limitation) — FR-03
- [ ] T-08 (#8) PII redaction + tests — FR-04
- [ ] T-09 (#9) Extraction output schema + LLM adapter interface + mock adapter — FR-05, FR-06, NFR-06, NFR-07
- [ ] T-10 (#10) Gemini adapter (timeout, bounded retry, delimited user data) — FR-05, NFR-02, NFR-04
- [ ] T-11 (#11) Completeness gate + deterministic resource mapping — FR-07, FR-08
- [ ] T-12 (#12) `POST /intake` returning preparation sheet; end-to-end test with mock — FR-09
- [ ] T-13 (#13) First real-model smoke run on synthetic inputs (evidence captured) — FR-05

## Sprint 3 — Review UI and security controls (29–31 Dec)
- [ ] T-14 (#14) Staff review page + review endpoint, non-identifying records — FR-10, NFR-10
- [ ] T-15 (#15) Metadata-only logging; test synthetic PII absent from logs/outbound payload — NFR-01
- [ ] T-16 (#16) Rate limit, body size limit, sanitised errors; tests — NFR-04, NFR-05
- [ ] T-17 (#17) Prompt-injection and malformed-output tests — NFR-02, FR-06
- [ ] T-35 (#35) Customer follow-up questions (one round) + primary system shown to staff — FR-13, D-023

## Sprint 4 — Evaluation (1–3 Jan)
- [ ] T-18 (#18) Synthetic evaluation set (48 cases incl. 13 by the student) with expected routes — FR-12
- [ ] T-19 (#19) Evaluation script: V0 vs V1 (mock + one real run), metrics table — FR-12

## Sprint 5 — Evidence and freeze (4–6 Jan)
- [ ] T-20 (#20) Architecture and data-flow diagrams (Mermaid)
- [ ] T-21 (#21) Screenshots, sanitised request/response examples, test output
- [ ] T-22 (#22) Security evidence pack (3 examples), README final, demo video (student)
