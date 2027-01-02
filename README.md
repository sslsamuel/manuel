# Manuel AI

A proof of concept for **human-supervised vehicle intake and workshop
planning** for independent garages. A customer describes a problem in everyday
language; Manuel AI screens it for obvious safety red flags, uses an LLM to
structure the description, and produces a **provisional** preparation sheet
that a garage employee must approve, edit or reject.

> Manuel AI is not an automated mechanic, diagnosis system or roadworthiness
> assessor. All outputs are provisional. All test data is synthetic.

_Status: in development (assessment prototype). Tasks are tracked in GitHub Issues (see `docs/tasks.md`)._

## Quick start

You need about 10 minutes, an internet connection and a terminal
(macOS/Linux: Terminal; Windows: PowerShell).

### 1. Install the tools

- **git**: https://git-scm.com/downloads (macOS: running `git --version` offers to install it).
- **uv** (installs Python and the project's packages for you; no separate Python install needed):

  ```bash
  # macOS / Linux
  curl -LsSf https://astral.sh/uv/install.sh | sh
  # Windows (PowerShell)
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```

  Close and reopen the terminal afterwards, then check with `uv --version`.

### 2. Download the project and install dependencies

```bash
git clone https://github.com/sslsamuel/manuel.git
cd manuel
uv sync        # downloads the right Python version and all dependencies into .venv
```

### 3. Check that everything works (no API key needed)

```bash
uv run pytest -q
```

All tests should pass. The tests never call a real AI model; they use a fake
provider (`tests/fakes.py`), so they are free and work offline.

**Windows:** if some tests fail with `PermissionError: [WinError 5] Access is denied`
under `AppData\Local\Temp\pytest-of-<you>`, Windows is blocking pytest's default
temporary folder. Tell pytest to use a folder inside the project instead, and
delete it afterwards:

```powershell
uv run pytest -q --basetemp .pytest-tmp-check
Remove-Item -Recurse -Force .pytest-tmp-check
```

pytest empties the `--basetemp` folder at the start of each run, so only use a
new, unused folder name.

### 4. Create your settings file: staff password (required) and Gemini key (optional)

Copy the example settings file:

```bash
cp .env.example .env        # Windows: copy .env.example .env
```

**Staff password (required for the staff page).** The staff page is protected
by a password that only lives in your `.env`. Generate a random one:

```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(24))"
```

Open `.env` in a text editor and set (or add) the line
`MANUEL_STAFF_PASSWORD=` followed by the generated value. It must be at least
16 characters and not a placeholder such as `change-me…`; otherwise the staff
page answers "Staff access is not configured" (the customer page still works).
When you open the staff page, the browser asks you to sign in: username
`staff`, password as in `.env`. Each installation has its own password.

On macOS/Linux, make `.env` readable only by you:

```bash
chmod 600 .env
```

(On Windows, files inside your user folder are by default readable only by your
account and administrators.) The password protects the staff page from other
people and devices that can reach the app; it does not protect against someone
who can already use your computer account, because they can read `.env`.

**Gemini API key (optional, free).** Without a key the app still runs: urgent
red-flag cases work as normal (they never use AI) and all other cases are safely
passed to staff as `MORE_INFORMATION_NEEDED` with reason `PROVIDER_NOT_CONFIGURED`.
To enable the AI step, create a free key in Google AI Studio
(https://aistudio.google.com/apikey) and set `GEMINI_API_KEY=` in `.env`.
Optionally set `GEMINI_MODEL` to use a different Gemini model.

`.env` is listed in `.gitignore`, so the password and key are never committed.
Never paste them into code, issues or screenshots. Restart the app after
changing `.env`.

### 5. Start the app

```bash
uv run python -m app
```

Run this from the `manuel` folder (that is where the app looks for `.env`).
Leave this terminal open; the app runs until you press **Ctrl+C**. It only
listens on your own computer (127.0.0.1) and prints one metadata-only log line
per request (no descriptions or personal data). Use `--port 8001` if port 8000
is busy.

### 6. Try it in the browser

1. **Customer page**: open http://127.0.0.1:8000 and describe a problem, e.g.
   *Make* `Kia`, *Model* `Ceed`, *Description* `The air conditioning only blows warm air.`
   Press **Send**. The customer only sees a reference number and a safety notice.
2. **Staff page**: open http://127.0.0.1:8000/staff and sign in (username
   `staff`, password from `.env`). The case appears in the
   queue (urgent first). Open it to see the provisional route, resource,
   standard slot, missing-information questions, the customer's original
   description and the redacted text that was sent to the AI.
3. **Decide**: approve, edit (route, resource, slot or vehicle systems) or
   reject (the garage declines the case) with a reason. Only decision metadata
   is saved, to `data/reviews.jsonl`. Raising a non-urgent case to urgent is
   also recorded as a safety incident in `data/incidents.jsonl` (no text).

Try an urgent case too, e.g. `The brakes have stopped working`: it goes straight
to `URGENT_MANUAL_REVIEW` without calling the AI.

Use made-up (synthetic) details only. Pending cases are kept in memory and are
**lost when the app stops**, so submit and review in the same session.

### Troubleshooting

| What you see | Likely cause | What to do |
|---|---|---|
| `uv: command not found` | Terminal opened before uv was installed | Close and reopen the terminal |
| `address already in use` | Something else is using port 8000 | `uv run python -m app --port 8001` |
| Staff page says "Staff access is not configured" | `MANUEL_STAFF_PASSWORD` is missing, shorter than 16 characters or a placeholder | Set it in `.env` as in step 4, then restart the app |
| The browser keeps asking for a sign-in | Wrong username or password | Username is `staff`; copy the password from `.env` exactly. After 10 wrong attempts in 5 minutes the app refuses sign-ins for a while: wait 5 minutes or restart the app |
| Every AI case shows `PROVIDER_NOT_CONFIGURED` | No key found | Check `.env` is in the `manuel` folder, contains `GEMINI_API_KEY=...`, and that you started the app from that folder; restart the app |
| Every AI case shows `PROVIDER_ERROR` | The app cannot reach Gemini (no internet, invalid key, or a network/VPN that blocks AI services). The staff page banner says which (e.g. "did not answer in time", "could not be reached", "rejected the app's key") | Run `uv run python scripts/check_provider.py` (one call) to see the failure type; check the key in AI Studio; try another network or turn off the VPN; restart the app after changing network |
| A request takes about 40 seconds, then `PROVIDER_ERROR` | Gemini did not answer within the 20-second limit (twice) | As above; the limit is deliberate so requests never hang |
| "Too many requests" on the customer page | Built-in rate limit (10 submissions per minute) | Wait a minute |
| The staff queue is empty after a restart | Pending cases are held in memory only | Submit the case again |

## API (for developers)

The generated interactive API docs (`/docs`, `/redoc`) are turned off: the app's strict Content Security Policy blocks the scripts they need. The endpoints are listed below; request and response models are in `app/main.py` and `app/schemas.py`.

| Method and path | Purpose |
|---|---|
| `POST /intake` | Customer submission; returns 201 with a reference (plus up to 3 optional follow-up questions if the description was unclear) |
| `POST /intake/{reference}/follow-up` | Customer's answers to the follow-up questions (one round) |
| `GET /staff`, `GET /staff/queue` | Staff page; pending cases (no description text). All `/staff` routes need HTTP Basic sign-in (`staff` + the password from `.env`) |
| `GET /staff/cases/{reference}` | Preparation sheet, original description, text sent to the AI |
| `POST /staff/cases/{reference}/review` | Approve / edit / reject; returns the stored decision record |
| `GET /options` | Allowed resources, slots, systems and rejection reasons |

```bash
curl -s -X POST http://127.0.0.1:8000/intake -H 'Content-Type: application/json' \
  -d '{"make":"Ford","model":"Focus","description":"The air conditioning is not blowing cold air."}'
```

Developers can add `--reload` to restart the app automatically on code changes
(this also clears pending cases).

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
