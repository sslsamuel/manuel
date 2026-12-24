
Manuel AI — project instructions
Context and objective
Manuel AI is a proof of concept (PoC) for human-supervised vehicle intake and workshop planning for independent garages. Customers describe symptoms in everyday language; the system structures their descriptions, identifies missing information and suggests a provisional workshop resource for staff review.
Assessment: 3,000-word report (+/-10%), worth 80% of the module. - in pdf in the root of manuel
Submission: 12 January 2027, 23:59 UK time; personal completion target: 8 January.
Target: A/A+. Prefer a small, working, well-tested and evidenced PoC over a feature-rich product. As of 23 December, time is limited; inspect actual progress before planning.
The Assessment 002 brief and latest Assessment 001 presentation are authoritative if available. This file summarises the agreed direction, not the complete rubric.
Scope and architecture
Manuel AI is NOT an automated mechanic, fault-diagnosis system, roadworthiness assessor or autonomous booking system. All results are provisional. A garage employee must approve, edit or reject them before any operational decision. Use synthetic vehicle scenarios only; no real customer or employer data.
Implement this vertical slice:

Accept vehicle make/model, optional year/mileage/warning lights, and free-text symptoms.
Validate input with strict schemas, length/range limits and rejection of unexpected fields.
Run deterministic safety screening BEFORE any AI call. Obvious red flags (e.g. severe braking/steering impairment, fuel leaks, smoke/fire, overheating) trigger URGENT_MANUAL_REVIEW and bypass the model. Rules are limited PoC controls, not validated automotive safety assurance.
For other inputs, use a real LLM through a replaceable adapter to extract structured information: supported vehicle systems, reported symptoms, warning indicators, missing-information questions, staff summary and ambiguity/unsupported indicators.
Validate model output against a constrained schema. Reject malformed or unsupported results; abstain on insufficient or contradictory information or provider failure. Do not treat a model's self-reported confidence as calibrated probability.
Use deterministic code to map supported systems to provisional resources. The model must not select final urgency, declare a vehicle safe, diagnose a fault or commit a booking. Lack of a safety-rule match does not establish safety.
Return a preparation sheet containing the extracted information, provisional route/resource, reason codes, missing questions, limitations and human_approval_required: true. Routes: URGENT_MANUAL_REVIEW, ROUTINE_DIAGNOSTIC (provisional only), MORE_INFORMATION_NEEDED.
Provide a minimal interface for staff to approve/edit/reject; record non-identifying review metadata. No real booking is created.
Preserve the Assessment 001 keyword-based prototype as a V0 baseline if available (three demonstrated routes: urgent, routine, clarification). Do not overwrite it or fabricate its history. The hybrid AI PoC is V1. DVSA MOT data is optional context, not labelled symptom-to-diagnosis training data. Defer live DVSA integration, predictive ML, authentication, payments, full scheduling, complex frontend and production infrastructure.
Implementation conventions
Prefer Python, FastAPI, Pydantic, pytest, Git and minimal HTML/JS. Follow existing repository conventions if present; avoid unnecessary frameworks and abstraction.
Separate schemas, safety screening, AI adapter, completeness gate, deterministic resource mapping, API routes and review logic. Suggested endpoint: POST /intake.
Use type annotations, clear names, small functions, explicit error handling and dependency injection where it aids testing. Keep model/network calls outside core deterministic logic.
Mock the AI provider in automated tests; separately run a small real-model demonstration using synthetic inputs. Configure credentials via environment variables, never hard-code or commit secrets. Keep .env ignored and supply .env.example with placeholders.
Inspect the repo first. Propose a small plan before significant edits, work incrementally, run relevant tests and report results/failures honestly. Do not silently rewrite working code, install unnecessary dependencies, incur paid API usage, publish, push or commit without user approval. Never claim a test or model call ran if it did not.
Security and evaluation
Design for three assessable privacy/security examples, each with a threat, likelihood/impact, justified controls, reproducible evidence and residual limitations:
Untrusted input/prompt injection: strict input/output schemas, bounded inputs, separate instructions from user data, deterministic routing outside the model, safe fallback. Test malicious prompts, malformed responses and unexpected fields; do not claim injection is eliminated.
Data minimisation/log leakage: no identity/contact fields; reject or redact obvious PII in free text before any external model call (recognise detection limitations); do not persist raw descriptions by default. Log only necessary metadata such as anonymous request ID, route, reason codes, model version and timing. Test synthetic PII is absent from outbound payloads/logs.
API abuse/secrets/error leakage: environment-based secrets, request/output limits, bounded retries/timeouts, simple rate limiting and sanitised errors. Test provider failures, limits and secret non-disclosure.
Create a transparent, author-created synthetic evaluation set (aim for 20–30 cases if feasible): red flags, ordinary symptoms, paraphrases, ambiguity, contradictions, unsupported cases, invalid payloads, injection and provider failures. Compare V0 vs V1 on shared applicable cases. Test that urgent cases bypass AI and every valid recommendation requires human review. Report route agreement, schema validity, extraction quality, abstention and failure handling; optionally latency/cost. These demonstrate functional feasibility, NOT real-world diagnostic accuracy, fairness or production safety.
Assessment evidence and workflow
Rubric: background 10%; proposed AI solution 20%; PoC/development process 30%; privacy/security 20%; conclusions 10%; written communication 10%. A-grade PoC requires convincing feasibility, professional process evidence and at least one high-quality accessible external deliverable (e.g. sanitised repo or demo video); A+ requires exceptional quality, not extra features alone.
Keep lightweight, genuine evidence from the start:

docs/: scope, functional/non-functional requirements with IDs, user stories, architecture/data-flow diagram, design decisions and actual Assessment 001 feedback when supplied. Record iterations and rationale, not invented feedback.
Track tasks against requirements and tests; use meaningful Git commits and preserve baseline evidence. Keep screenshots, test outputs, sanitised request/response examples, failed approaches and design revisions as they occur.
Maintain docs/ai-usage-log.md: date, tool/model, purpose, material used, validation and changes. Distinguish product AI from Claude/other AI coding assistance. AI coding is permitted but must be disclosed/evidenced; the student must understand, verify and own every submitted implementation decision.
Preserve reproducible setup instructions and screenshots for the report. Use genuine verified sources; never invent citations, measured results, feedback, tests or benefits. No PII, employer IP, credentials or private information in evidence or published material.
Priorities for remaining time
Inspect current repo; freeze minimal requirements, preserve V0, set up Git/task tracking and the AI-use log.
Implement/test input schemas, safety layer, intake endpoint and a real structured extraction adapter with output validation and safe fallback. Get a working end-to-end request early.
Add minimal staff review interface and non-identifying decision record; implement/test three security controls and compare V0/V1 on synthetic cases.
Capture final evidence, reproducible README, demonstration and limitations; freeze features promptly to protect report-writing time before 8 January.
If time runs short, prioritise real AI extraction, safe deterministic boundaries, automated tests and evidence over UI polish. Flag omissions and trade-offs to the student rather than expanding scope or inventing completion. Do not write the assessed report unless explicitly requested.


