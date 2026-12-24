# Manuel AI

A proof of concept for **human-supervised vehicle intake and workshop
planning** for independent garages. A customer describes a problem in everyday
language; Manuel AI screens it for obvious safety red flags, uses an LLM to
structure the description, and produces a **provisional** preparation sheet
that a garage employee must approve, edit or reject.

> Manuel AI is not an automated mechanic, diagnosis system or roadworthiness
> assessor. All outputs are provisional. All test data is synthetic.

_Status: in development (assessment prototype). See `docs/tasks.md`._

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync                 # installs Python 3.15 env and dependencies
uv run pytest           # run the test suite (AI provider is mocked)
```

## Configuration

Copy `.env.example` to `.env`. Only `GEMINI_API_KEY` is required for real AI
calls (free Google AI Studio key). Without a key, AI-dependent requests safely
return `MORE_INFORMATION_NEEDED` (`PROVIDER_NOT_CONFIGURED`); urgent red-flag
cases still work because they never call the model. Optional:
`GEMINI_MODEL` overrides the default model. Automated tests never need a key:
they use a fake provider from `tests/fakes.py`.

## Run the API

```bash
uv run python -m app            # 127.0.0.1 only, access log off (add --reload when developing)
# open http://127.0.0.1:8000/docs for interactive API docs
curl -s -X POST http://127.0.0.1:8000/intake -H 'Content-Type: application/json' \
  -d '{"make":"Ford","model":"Focus","description":"The air conditioning is not blowing cold air."}'
```

## Real-model demonstration

Sends five synthetic cases through the pipeline with the real model and saves
results to `docs/evidence/`:

```bash
uv run python scripts/smoke_real_model.py
```

## Pipeline

1. Strict input validation (Pydantic, unknown fields rejected)
2. Deterministic red-flag screen → `URGENT_MANUAL_REVIEW`, **model not called**
3. PII redaction (email, phone, plate, postcode, VIN, cued names)
4. LLM structured extraction (Gemini, JSON schema) via replaceable adapter
5. Strict local re-validation; disallowed statements rejected; failures abstain
6. Deterministic completeness gate and resource mapping
7. Preparation sheet with reason codes, limitations, `human_approval_required: true`

## V0 baseline

The Assessment 001 keyword prototype, reconstructed from the 001 slides
(see `docs/design-decisions.md`, D-002):

```bash
uv run python v0_baseline/manuel_ai_prototype_demo.py
```

## Documentation

- `docs/scope.md` — scope and routes
- `docs/requirements.md` — functional / non-functional requirements
- `docs/user-stories.md`
- `docs/design-decisions.md` — dated decision log, including changes from 001
- `docs/ai-usage-log.md` — product AI vs development AI usage
- `docs/assessment-001/feedback.md` — 001 feedback and how it is used
