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

## D-011 — Switch package mirror to public PyPI (2026-12-24)
- **Finding:** The first CI run failed because `uv.lock` had been resolved against a package mirror that GitHub Actions cannot reach.
- **Decision:** Switch the project's package mirror to public PyPI by declaring it as the default index in `pyproject.toml`, and regenerate `uv.lock` (same 42 packages, no version changes).
- **Rationale:** A project-level index makes the build reproducible on any machine, independent of local configuration.
- **Lesson:** CI acts as an independent reproducibility check: the problem was invisible on the development machine.

## D-012 — Remove the app's mock provider mode (2026-12-24)
- **Context:** The fake provider used by tests also lived in `app/` and could be enabled in the running app with `MANUEL_LLM_PROVIDER=mock`. It returned the same canned extraction for every input.
- **Decision:** Move it to `tests/fakes.py` and remove the setting. The app uses Gemini when a key is configured, otherwise no provider (safe abstention, `PROVIDER_NOT_CONFIGURED`; urgent rules still work).
- **Rationale:** Test doubles should not ship with production code; a canned "offline mode" would make demonstrations misleading. Raised by the student during review of the Sprint 2 file structure.
- **Consequences:** Provider selection extracted into `build_provider(settings)` so it is testable without reading the developer's `.env`. A test checks that no `app/` module imports test code.

## D-013 — Allowlisted, metadata-only audit logging (2026-12-24)
- **Decision:** One JSON log line per request built from an explicit field allowlist (request ID, route, reason codes, AI used, model ID, prompt version, latency, redaction *types*, description length). Emitting any other field raises an error (fail closed). Rejected requests log field names and error types only; names of unexpected fields are replaced with `<unexpected_field>` because they are attacker-controlled text. HTTP-client library loggers are raised to WARNING; the uvicorn access log is disabled in the documented run command because it records client IP addresses.
- **Rationale:** UK GDPR data minimisation: logs are needed for monitoring and a future shadow-mode pilot, not for identity. An allowlist is safer than a denylist because new fields are excluded by default.
- **Evidence:** `tests/test_logging.py`; `docs/evidence/audit-log-sample-2026-12-24.txt` (complete process output of a real run: two metadata lines, zero matches for the synthetic identifiers); mutation check 8/8.
- **Residual risk:** Request IDs and timings could still be correlated with other systems' logs; log retention and access control are out of PoC scope.

## D-014 — Detect lowercase current-format plates (2026-12-24)
- **Context:** Plates were matched uppercase-only to avoid redacting car talk such as "my x5 has" (D-001 era pii.py). Raised by the student in review.
- **Decision:** Match the current format (`AB12 CDE`) case-insensitively; keep the older prefix format (`A123 BCD`) uppercase-only, since that format is where lowercase false positives occur.
- **Evidence:** `tests/test_pii.py` (lowercase current plates redacted; "my x5 has", "the a4 and c200", "mk7 golf" untouched; lowercase older plates documented as a known miss).

## D-015 — Abuse limits, sanitised errors and secret non-disclosure (2026-12-24)
- **Decisions:**
  - Request bodies over 8 KiB are rejected with 413 using FastAPI's built-in `max_body_size` (a maintained framework control in preference to custom middleware). Streamed bodies without `Content-Length` are also limited (tested).
  - In-memory sliding-window rate limit: 10 intakes per client per minute → 429 with `Retry-After`. The check runs before the model is called, so floods cannot exhaust the free model quota. Client addresses are held in memory only and never logged.
  - Catch-all handler: unexpected exceptions return `{"detail": "Internal error", "error_id": …}`; the log records the exception *type* and the same `error_id` only, never the exception message (messages can contain data or secrets).
  - `python -m app` entry point starts the server on 127.0.0.1 with the access log disabled, so these defaults no longer depend on remembering command-line flags.
  - Secret scanning: see D-016.
- **Evidence:** `tests/test_security_controls.py`; `docs/evidence/abuse-controls-demo-2026-12-24.txt` (real server: 413, 10×200 then 429 with `Retry-After: 59`, 404; server output contains no client addresses); mutation check 12/12.
- **Residual risks / limitations:** Rate-limit state is per process and resets on restart; behind a proxy, clients may share one address. A distributed attacker using many addresses is not stopped. The 413 response is the framework's plain-text body rather than JSON. Production would use an API gateway or shared store, authentication and monitoring/alerting.

## D-016 — Secret scanning: GitHub push protection plus a format-independent backstop (2026-12-24)
- **First approach:** a test matching Google's legacy key format (`AIza…`).
- **Finding (student review):** the project's actual AI Studio key uses a newer format, so the test would not have detected it. The student also questioned format-specific scanning in general, since the adapter design allows other providers with other key formats.
- **Decision:** GitHub secret scanning with push protection enabled on the repository as the primary control (maintained detection across many providers; blocks a push before content becomes public). The format-pattern test was removed and replaced by a provider-agnostic backstop: `test_repository_does_not_contain_real_secrets` checks that no repository file contains the *actual values* of environment variables named `*API_KEY`, `*SECRET` or `*TOKEN`. It reads the environment only (never `.env`), reports variable and file names only, and skips where no secrets exist (CI needs none).
- **Evidence:** verified by planting a value: the test failed naming only the variable and file, then passed once removed. Nothing matching either Google key format exists in the git history.
- **Residual risk:** GitHub's detection only covers formats it recognises (support for the newer Google format was not confirmed); the backstop only runs when the developer has the key loaded; neither scans for secrets that were never in this environment.

## D-017 — Unicode normalisation of the description at the input boundary (2026-12-24)
- **Finding:** The prompt-injection suite (#17) was written before any code change and run against the existing code: 4 of 34 tests failed. Fullwidth letters ("ｂｒａｋｅｓ ｆａｉｌｅｄ"), zero-width spaces inside words and a soft hyphen inside "smoke" let genuine red-flag phrases bypass the deterministic safety rules (so urgent cases would have reached the model instead of being escalated), and fullwidth angle brackets could spoof the prompt's `</customer_description>` delimiter because only ASCII `<`/`>` were neutralised.
- **Decision:** Normalise the description once, at the schema boundary, before length checks, the safety screen, redaction and prompt building: Unicode NFKC, remove invisible format characters (category Cf: zero-width characters, soft hyphen, bidirectional overrides), replace other control characters with spaces (`app/text.py`).
- **Rationale:** One canonical form for every downstream control removes a whole class of evasion instead of patching individual rules; doing it before the length check stops invisible characters being used as padding.
- **Evidence:** `docs/evidence/prompt-injection-before-after-2026-12-24.txt` (4 failed → all pass); `tests/test_text.py`; mutation check 13/13.
- **Residual risk:** Cross-script homoglyphs (e.g. Cyrillic "а") are not mapped by NFKC and still evade the rules (documented as a test); such cases rely on the model's escalation-only flag and human review. A model manipulated into returning a *valid but wrong* extraction cannot be detected by schema checks (documented as a test); it still cannot bypass the safety rules, choose a resource or skip human approval. Real-model injection resistance is measured in the evaluation (#18/#19).

## D-018 — Separate customer and staff pages; intake returns an acknowledgement only (2026-12-28)
- **First approach (ui-design v1):** one page where a user submits a description and the preparation sheet and review buttons appear below it.
- **Finding (student design review):** in practice the customer and the garage employee are different people on different devices; a shared page would show the customer the provisional route and AI output, which is staff information.
- **Decision:** `/` is a customer form and `/staff` is a staff review page. `POST /intake` returns 201 with a reference, a "received" message and a fixed general safety notice ("If you think your vehicle may be unsafe, don't drive it. Call the garage."). The sheet is only available through the staff endpoints. Customers are told in general that AI assists staff, but not per case whether it was used or what it produced.
- **Rationale:** The route is provisional and only meaningful after human review (FR-09); showing it to customers could be read as a diagnosis or a safety judgement, which the system must not make. It also reduces what an attacker probing the intake endpoint can learn about the model's behaviour.
- **Consequences:** Breaking change to the `/intake` response (previously 200 with the sheet); API tests updated. Real-model smoke script unaffected (it calls the pipeline directly).
- **Evidence:** `tests/test_api.py`, `tests/test_review.py`; `docs/evidence/staff-review-flow-2026-12-28.md`.

## D-019 — In-memory review queue; staff see the original description (2026-12-28)
- **Decision:** Pending cases are held in memory only (maximum 200, 24-hour expiry, oldest evicted first) and **deleted as soon as a decision is recorded**. Only decision metadata is written to disk (`data/reviews.jsonl`): IDs, decision, original/final route, which fields changed, rejection reason, original reason codes, whether AI was used, model ID. Free-text descriptions are never persisted (NFR-01). A second decision on the same case returns 409; references of reviewed cases are remembered (bounded) for that purpose only.
- **Staff view:** staff see the customer's original description as well as the redacted text sent to the model (student review question: redaction protects data sent to the external AI provider; the garage already holds the customer relationship and needs the full text to act). Both are shown so staff can see exactly what the AI received.
- **Controls on the staff side:** strict Content Security Policy (`script-src 'self'`, no inline code, `frame-ancestors 'none'`), `nosniff`, `no-referrer`; all page text inserted with `textContent` so a description containing HTML or script is shown, not executed (OWASP LLM05); separate staff rate limit (60/min); attacker-chosen URL paths logged as `<other_path>`; review requests reject unexpected fields and invalid combinations.
- **Process finding (mutation check):** the first header test compared responses with the app's own `SECURITY_HEADERS` setting, so weakening the policy to `script-src 'self' 'unsafe-inline'` changed the expectation too and all 228 tests passed (18/19 mutations caught). Added `test_content_security_policy_blocks_inline_code_and_framing`, which checks each directive against fixed values; the mutation is now caught (19/19).
- **Residual risks:** The staff endpoints have **no authentication**: anyone who can reach the server can read pending descriptions. Acceptable only because the PoC runs on 127.0.0.1 with synthetic data; a pilot would need staff login, TLS and access logging (out of scope per CLAUDE.md). Pending cases are lost on restart, and the queue assumes a single server process (several workers would each have their own queue; production would need a shared store). "Deleted" means removed from the application, not securely erased: the text can remain in process memory until overwritten, or reach swap. Original descriptions may still contain PII that redaction missed or was not designed to catch, held in memory for up to 24 hours.
- **Evidence:** `tests/test_review.py` (queue order, expiry, eviction, one decision per case, records contain no synthetic PII, headers, CSP directive values, path traversal, no HTML sinks in JS); `docs/evidence/mutation-check-2026-12-28.txt` (19/19); flow demo (0 PII matches in records and log).

## D-020 — Standard assessment slot instead of a predicted duration; staff can correct systems (2026-12-28)
- **Context:** The student asked whether the system should estimate how long a job will take, since that is what helps the garage plan.
- **Decision:** For ROUTINE_DIAGNOSTIC cases the sheet shows a **standard initial-assessment slot** from a garage-owned lookup table per vehicle system (the longest of the identified systems), chosen from 30/60/90/120 minutes. It is not an estimate of repair time and the model plays no part in choosing it. Staff can change the route (including downgrading an urgent case), resource, slot or the list of vehicle systems; every change is recorded as metadata (`route_changed`, `slot_changed`, `systems_corrected`, ...).
- **Rationale:** No labelled data exists to predict job duration (D-003), and a model-produced number would look more precise than it is. A transparent lookup the garage controls still gives a planning starting point. Recording staff corrections produces the data a future version would need to evaluate or learn from, without claiming accuracy now.
- **Consequences:** The slot values in `app/resources.py` are illustrative placeholders, not industry figures; a garage would set its own. Manual downgrades of urgent cases are allowed because the human is the decision-maker; they are flagged (`route_changed: true`) so they can be audited.
- **Evidence:** `tests/test_review.py`, `tests/test_api.py`; flow demo (urgent case downgraded with `route_changed: true`, `slot_changed: true`).

## D-021 — Extend safety rules to everyday failure wordings (2026-12-29)
- **Finding (student's manual test on a Windows device):** "the power steering doesnt work when i drive" reached `URGENT_MANUAL_REVIEW` only because the model raised its safety flag (`MODEL_SAFETY_FLAG`, D-008); no deterministic rule matched. A probe of 17 everyday red-flag wordings against all rules found the screen caught only 1. The gaps were "doesn't/doesnt/don't work", "stopped working", "broken", "lost my brakes / lost power steering", "petrol smell", "coming out", "running hot", "temperature warning", "gauge in the red" and "burning smell".
- **Risk:** when the provider is unavailable (as observed during manual testing on 2026-12-28), these cases would have routed to `MORE_INFORMATION_NEEDED` instead of urgent. This is 001 risk R1, safety false negative.
- **Decision:** add a shared "not working" phrase list (missing or curly apostrophes allowed, as typed on phones) to the braking and steering rules; accept "lost my/the brakes" and "lost (power) steering"; add reversed fuel wordings ("petrol smell", "fuel fumes", "coming out"); add overheating wordings ("running hot", "temperature warning/light", "gauge … in the red"); add "burning smell" to smoke/fire. Tracked as issue #33.
- **Rationale:** the rules are the layer that must work without the model. For this layer, over-escalation to a human is the accepted failure mode: a false urgent costs staff time, while a missed red flag is a safety risk.
- **Evidence:** `docs/evidence/safety-rule-gaps-before-after-2026-12-29.txt` (probe 1/17 → 17/17 caught, 0/7 benign wordings flagged before and after); 26 new tests in `tests/test_safety.py`, 20 of which fail against the old rules; new mutation (disable the phrase list) caught; mutation check 20/20.
- **Accepted over-escalation (documented as tests):** "The brakes squeak and the radio doesn't work" escalates, because the rule cannot tell which part "doesn't work". "The brake light bulb is broken" escalates, because "brake light" may mean the red dashboard warning light. Staff can downgrade, and downgrades are recorded.
- **Residual risk:** wording rules cannot cover every paraphrase (e.g. "the middle pedal barely slows the car" is still missed, documented as a test) and recognise English only. Such cases rely on the model's escalation-only flag and on human review. The evaluation (#18/#19) measures the rules on wordings written separately from these fixes.

## D-022 — Record why the AI failed and how many tokens it used; clearer failure handling on both pages (2027-01-02)
- **Finding (manual testing, 28 Dec):** the provider was unreachable. Some requests timed out (about 41 s: two 20-second attempts), others failed immediately at connection. In both cases the app failed safely (`PROVIDER_ERROR`, `MORE_INFORMATION_NEEDED`, staff review), but the log could not show *which* failure happened. The real-model smoke run on 29 Dec had the same gap: one case failed after 3.3 s with no recorded cause. During the wait the customer page also looked frozen.
- **Decision:**
  - The adapter classifies every failure into a fixed list: `TIMEOUT`, `CONNECTION`, `RATE_LIMITED`, `AUTH`, `SERVER_ERROR`, `CLIENT_ERROR`, `EMPTY_OR_BLOCKED`, `OTHER`. It looks only at exception types and HTTP status codes. The type is stored on the sheet and logged as `provider_error_type`; the provider's message is still never logged or shown (NFR-03, NFR-05).
  - Token counts (input, output including any thinking tokens) are returned by the adapter and logged on intake and follow-up events (`input_tokens`, `output_tokens`). This is 001 gap G4 (usage monitoring) and gives the evaluation a measured cost basis (NFR-09).
  - Staff page: a banner on affected cases ("AI unavailable: *reason*. This case was not analysed…") and an "AI unavailable" marker in the queue. Customer page: the Send button reads "Sending… this can take up to a minute" while waiting.
  - `scripts/check_provider.py` makes one call and prints OK or the failure type, the time taken and the token counts, never the key or messages.
- **Also fixed (found by the student's manual test of D-023):** when a follow-up answer matched a safety rule, the staff page said "AI not used" and "Not sent to the AI", although the description *had* been sent in the first step to write the questions. The case now keeps the first step's "what the AI received" text, states that the answers were not sent, and explains that the AI did not make the urgent decision. The round-1 AI analysis is not shown on these urgent cases: it predates the answers and could lead staff to play the case down.
- **Rationale:** a failure type is operational metadata, not customer data, so logging it keeps to D-013's allowlist approach. Without it, an outage, a wrong key and a retired model all look the same to staff and to the evaluation.
- **Evidence:** `tests/test_provider_failures.py` (31 tests: 14 error mappings built locally without network, no message text in logs, token counts logged and empty when the AI is not called, queue marker, staff texts for every type); updated `tests/test_follow_up.py`; new mutation (round-1 text kept) caught, mutation check 25/25; `docs/evidence/provider-check-2027-01-02.txt` (1 call: OK in 5.3 s, 601 input / 175 output tokens).
- **Residual risk:** the classification depends on the SDK's exception types and may need updating when the SDK changes; anything unrecognised is recorded as `OTHER` and still fails safe. Timeout and retry settings (20 s × 2) are unchanged, so a customer can still wait up to about 41 s.

## D-023 — Customer follow-up questions; prompt v3 (primary system first, English only) (2026-12-29)
- **Finding (student's re-review of the Assessment 001 presentation):** 001 proposed that the system asks the customer for missing details. V1 only showed the suggested questions to staff, who would have to phone the customer. This is a gap against the 001 aim (gap G1). 001 also showed a single main system on the preparation sheet (gap G5).
- **Decision (revises D-018):** when a case is `MORE_INFORMATION_NEEDED` **only because the description was unclear** (`AMBIGUOUS_DESCRIPTION`, `CONTRADICTORY_INFORMATION`, `NO_SUPPORTED_SYSTEM`), the acknowledgement includes up to **3** of the model's questions, each with its own optional text box (≤300 characters). The customer may answer once (`POST /intake/{reference}/follow-up`) or skip. No questions are offered for urgent, routine, unsupported (e.g. injection attempts), malformed or provider-failure cases. These are the only AI-generated words a customer ever sees; the route, reason codes and other AI output remain staff-only.
- **Same controls as the description:** the answers go through the deterministic safety rules **first** (a red flag routes to urgent and the model is not called again), then PII redaction, then a second extraction with the answers in a separate `<follow_up_answers>` data block (delimiters neutralised), then the same output validation and gates. Only the answers are screened, not the model-written questions, so a question like "Do the brakes feel spongy?" cannot escalate a case by itself (tested).
- **Question filter (defence in depth for data minimisation):** a question that mentions name, phone, email, address, postcode, registration, card/bank details etc. is never shown to the customer (staff still see it). The prompt also tells the model never to ask for these.
- **One round only:** the round is reserved atomically before the model call; a second submission, answers after a staff decision, or answers to a case with no questions get `409`; a wrong number of answers gets `422` without using up the round. The follow-up shares the intake rate limit (10/min).
- **Records and logs:** the staff page shows the questions and answers and marks the case "Answered follow-up". A new `follow_up` audit event records counts only (questions offered, answers given, characters, route before/after), never the text. The review record gains `follow_up_answered` (true/false).
- **Prompt v3:** (1) rules for the follow-up block; (2) questions must be written so they can be shown directly to the customer and must not suggest a cause; (3) **list the most relevant system first**. The staff page shows it as "AI's suggested primary system" (G5). The order affects only the display order of resources, never the route or slot. (4) **Write every output field in English.** The customer form asks for English. Multilingual questions were rejected by the student: staff could not check what the customer had been asked, and the safety rules recognise English only.
- **Real-model check (free tier, 8 calls):** `docs/evidence/real-model-follow-up-2026-12-29.json`: vague case → 3 questions offered → answers → `ROUTINE_DIAGNOSTIC` with `STEERING_SUSPENSION` listed first, phone number redacted before sending; red-flag answer → urgent with 0 model calls; injection in an answer → stayed `MORE_INFORMATION_NEEDED`. (The scripted answers were written before the questions were known, so they do not line up with the questions; the model still extracted the facts.) Smoke rerun with v3: `docs/evidence/real-model-smoke-2026-12-29-run4-prompt-v3.json`: 4/5 as intended; S1 returned `PROVIDER_ERROR` once and failed safe (the error type was not yet logged; it is recorded from D-022 onwards).
- **Evidence:** `tests/test_follow_up.py` (40 tests); three new mutations (no safety screen on answers, no personal-detail filter, no one-round limit) all caught, mutation check 23/23.
- **Residual risks:** (1) the reference number works like a link: anyone who has it can add answers once, until staff decide (it is a random UUID shown only to the submitter, not authentication). (2) Staff who opened a case before the answers arrived see a stale view until they refresh; a staff decision made while the model is re-running wins and the answers are discarded (`409` to the customer). (3) A short answer such as "yes" to a model-written safety question cannot be caught by the wording rules and relies on the model's escalation-only flag and human review. (4) English only. (5) The model may still write a poor or leading question; customers are told the questions are optional and staff review every case.

## D-024 — Safety incident register: staff escalation to urgent (2027-01-02)
- **Finding (student's re-review of the Assessment 001 presentation, gap G2):** 001 proposed tracking safety incidents. V1 recorded every staff decision, but a case the system under-rated was not distinguished from any other edit.
- **Decision:** when staff **edit a routine or more-information case to urgent**, the decision record gets `safety_escalation: true`, an incident record is appended to `data/incidents.jsonl` (gitignored) and a `safety_incident` audit event is logged. The record holds IDs, time, the original route and reason codes, whether the AI was used, model and prompt version, the corrected systems (optional; the staff page asks for them) and whether follow-up questions were answered. No description, answers or identity.
- **What is not an incident:** approving an urgent case, downgrading an urgent case (over-escalation, the accepted failure mode of D-021; still recorded as `route_changed`), and edits that keep the route.
- **Rationale:** a staff escalation to urgent is the observable sign of a safety false negative (001 risk R1): both the rules and the AI missed something a human judged urgent. The register tells a garage which wordings the rules should learn next, with the evidence (reason codes, AI used or not, prompt version) to investigate, and without storing customer text. In a pilot it gives a measurable safety indicator alongside the override rate.
- **Evidence:** `tests/test_incidents.py` (incidents from routine and more-information cases; no incident for seven other decision types; no synthetic PII in the register, review file or log; allowlisted event fields); new mutation (escalation flag disabled) caught, mutation check 26/26.
- **Residual risk:** an incident depends on staff noticing the problem; a missed red flag that staff also miss is not recorded. An incident points at a case but the text is gone by then (D-019), so investigating the wording needs the customer to be contacted or a separate, consented process.

## D-025 — Reject means the garage declines the case (2027-01-02)
- **Finding (student design review):** the V1 reject reasons mixed two meanings. `WRONG_SYSTEM`, `MISSED_SAFETY_ISSUE` and `NOT_ENOUGH_INFORMATION` described errors in the AI sheet; `NOT_A_VEHICLE_ISSUE` described a case the garage would not take. In a garage, "reject" means declining the customer's request.
- **Decision:** Reject now means **the garage declines the case**, with reasons `NOT_A_VEHICLE_ISSUE`, `SERVICE_NOT_OFFERED`, `DUPLICATE`, `SUSPECTED_ABUSE`, `OTHER`. Errors in the sheet are corrected with **Edit**: wrong system → corrected systems; missed safety issue → route to urgent (an incident, D-024); not enough information → route to more information. The stored value stays `REJECTED`, matching the brief's approve/edit/reject wording; the staff page labels it "Reject (garage declines the case)" and explains when to use Edit instead.
- **Rationale:** with one meaning per decision, the records answer two different questions cleanly: how often staff correct the AI (edits, corrected systems, incidents) and why the garage turns work away (decline reasons). The old mix would have counted a missed safety issue as a "rejection" rather than an incident.
- **Consequences:** the removed reasons now return `422`. `docs/evidence/staff-review-flow-2026-12-28.md` still shows the old reason `NOT_ENOUGH_INFORMATION`; it is left unchanged as a historical record. Local demo files in `data/` may contain old values.
- **Evidence:** `tests/test_incidents.py` (new reasons accepted and listed by `/options`; old reasons rejected); `tests/test_review.py` updated.

