"""FastAPI application: customer intake, staff review queue and the two web pages.

Run locally:  uv run python -m app
(starts uvicorn on 127.0.0.1 with the access log disabled; see app/__main__.py)
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import Awaitable, Callable
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.audit import configure_logging, log_intake, log_internal_error, log_rejection, log_review
from app.config import Settings, load_dotenv
from app.explanations import REASON_TEXT, ROUTE_TEXT
from app.llm.base import ExtractionProvider
from app.llm.prompt import PROMPT_VERSION
from app.pipeline import run_intake
from app.ratelimit import SlidingWindowRateLimiter, retry_after_header
from app.resources import RESOURCE_OPTIONS, SLOT_OPTIONS
from app.review import (
    CaseAlreadyReviewed,
    CaseNotFound,
    Decision,
    RejectionReason,
    ReviewQueue,
    ReviewRecord,
    ReviewRecorder,
    ReviewRequest,
)
from app.schemas import IntakeRequest, PreparationSheet, Route, VehicleSystem, WarningLight

# NFR-04 abuse limits. A valid intake is well under 8 KiB (description <= 1000
# characters); anything larger is rejected with 413 before it is parsed.
MAX_BODY_BYTES = 8 * 1024
INTAKE_REQUESTS_PER_MINUTE = 10
STAFF_WRITES_PER_MINUTE = 60

STATIC_DIR = Path(__file__).parent / "static"
DATA_DIR = Path(os.environ.get("MANUEL_DATA_DIR", "data"))

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}

configure_logging()

app = FastAPI(
    title="Manuel AI",
    version="0.2.0",
    description="Human-supervised vehicle intake PoC. All outputs are provisional and require staff approval.",
    max_body_size=MAX_BODY_BYTES,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

intake_rate_limiter = SlidingWindowRateLimiter(limit=INTAKE_REQUESTS_PER_MINUTE, window_seconds=60.0)
staff_rate_limiter = SlidingWindowRateLimiter(limit=STAFF_WRITES_PER_MINUTE, window_seconds=60.0)
review_queue = ReviewQueue()
_recorder = ReviewRecorder(DATA_DIR / "reviews.jsonl")


# --- Dependencies ----------------------------------------------------------------------


def build_provider(settings: Settings) -> ExtractionProvider | None:
    """Real Gemini provider if a key is configured, otherwise None (safe abstention).

    There is deliberately no fake/offline mode in the app (D-012): test doubles
    live in tests/ only.
    """
    if not settings.gemini_api_key:
        return None
    from app.llm.gemini import GeminiProvider  # imported lazily: unit tests never construct the SDK client

    return GeminiProvider(api_key=settings.gemini_api_key, model_id=settings.gemini_model)


@lru_cache(maxsize=1)
def get_provider() -> ExtractionProvider | None:
    """Build the provider once per process from the environment (and .env if present)."""
    load_dotenv()
    return build_provider(Settings.from_env())


def get_recorder() -> ReviewRecorder:
    return _recorder


def _rate_limit(limiter: SlidingWindowRateLimiter, request: Request) -> None:
    """Per-client limit; the client address is used in memory only, never logged."""
    client_key = request.client.host if request.client else "unknown"
    wait = limiter.check(client_key)
    if wait is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again shortly.",
            headers={"Retry-After": retry_after_header(wait)},
        )


def enforce_intake_rate_limit(request: Request) -> None:
    _rate_limit(intake_rate_limiter, request)


def enforce_staff_rate_limit(request: Request) -> None:
    _rate_limit(staff_rate_limiter, request)


# --- Response models ---------------------------------------------------------------------

SAFETY_NOTICE = "If you think your vehicle may be unsafe, don't drive it. Call the garage."


class IntakeAcknowledgement(BaseModel):
    """All a customer receives: no route, reason codes, resource or AI output (D-018)."""

    reference: str
    status: Literal["RECEIVED"] = "RECEIVED"
    message: str = "Thanks, we've received your request. A member of staff will review it."
    safety_notice: str = SAFETY_NOTICE


class QueueItem(BaseModel):
    reference: str
    received_at: str
    route: Route
    make: str
    model: str


class CaseView(BaseModel):
    reference: str
    received_at: str
    sheet: PreparationSheet
    customer_description: str
    text_sent_to_ai: str | None


# --- Security headers and error handling -----------------------------------------------


@app.middleware("http")
async def add_security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


_KNOWN_FIELDS = frozenset(IntakeRequest.model_fields) | frozenset(ReviewRequest.model_fields)


def _field_name(loc: tuple[Any, ...]) -> str:
    return ".".join(str(p) for p in loc if p != "body")[:60]


def _loggable_field(name: str) -> str:
    """Field names of unexpected fields are attacker-controlled text, so they are not logged."""
    return name if name.split(".")[0] in _KNOWN_FIELDS else "<unexpected_field>"


@app.exception_handler(RequestValidationError)
async def sanitised_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return field locations and error types only: never echo submitted values (NFR-05, NFR-01)."""
    errors = [{"field": _field_name(e["loc"]), "error": e["type"]} for e in exc.errors()]
    log_rejection(
        path=_loggable_path(request.url.path),
        status=422,
        errors=[{"field": _loggable_field(e["field"]), "error": e["error"]} for e in errors],
    )
    return JSONResponse(status_code=422, content={"detail": "Invalid request", "errors": errors})


@app.exception_handler(StarletteHTTPException)
async def logged_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """4xx responses raised by the app or framework (404, 405, 409, 413, 429): log status only."""
    log_rejection(path=_loggable_path(request.url.path), status=exc.status_code, errors=[])
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)


@app.exception_handler(Exception)
async def sanitised_internal_error(request: Request, exc: Exception) -> JSONResponse:
    """Any unexpected failure: generic message plus an error ID; no stack trace or exception text (NFR-05)."""
    error_id = str(uuid.uuid4())
    log_internal_error(path=_loggable_path(request.url.path), error_type=type(exc).__name__, error_id=error_id)
    return JSONResponse(status_code=500, content={"detail": "Internal error", "error_id": error_id})


def _loggable_path(path: str) -> str:
    """Paths can contain attacker-chosen text; log only known route shapes."""
    if path.startswith("/staff/cases/"):
        return "/staff/cases/{reference}" + ("/review" if path.endswith("/review") else "")
    known = {"/", "/staff", "/intake", "/options", "/staff/queue", "/docs", "/openapi.json"}
    return path if path in known else "<other_path>"


# --- Pages ---------------------------------------------------------------------------------


@app.get("/", include_in_schema=False)
def customer_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "customer.html")


@app.get("/staff", include_in_schema=False)
def staff_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "staff.html")


@app.get("/options")
def options() -> dict[str, Any]:
    """Choices and display texts for both pages (single source of truth)."""
    return {
        "warning_lights": [w.value for w in WarningLight],
        "routes": [{"value": r.value, "label": ROUTE_TEXT[r]} for r in Route],
        "resources": list(RESOURCE_OPTIONS),
        "slot_minutes": list(SLOT_OPTIONS),
        "systems": [s.value for s in VehicleSystem],
        "decisions": [d.value for d in Decision],
        "rejection_reasons": [r.value for r in RejectionReason],
        "reason_text": {code.value: text for code, text in REASON_TEXT.items()},
    }


# --- Customer intake ---------------------------------------------------------------------


@app.post(
    "/intake",
    status_code=201,
    response_model=IntakeAcknowledgement,
    dependencies=[Depends(enforce_intake_rate_limit)],
)
def intake(request: IntakeRequest, provider: ExtractionProvider | None = Depends(get_provider)) -> IntakeAcknowledgement:
    started = time.perf_counter()
    outcome = run_intake(request, provider)
    review_queue.add(outcome.sheet, customer_description=request.description, text_sent_to_ai=outcome.text_sent_to_ai)
    log_intake(
        outcome.sheet,
        latency_ms=round((time.perf_counter() - started) * 1000),
        prompt_version=PROMPT_VERSION,
        description_chars=len(request.description),
    )
    return IntakeAcknowledgement(reference=outcome.sheet.request_id)


# --- Staff review ----------------------------------------------------------------------------


@app.get("/staff/queue", response_model=list[QueueItem])
def staff_queue() -> list[QueueItem]:
    return [
        QueueItem(
            reference=c.sheet.request_id,
            received_at=c.received_at_utc,
            route=c.sheet.route,
            make=c.sheet.vehicle.make,
            model=c.sheet.vehicle.model,
        )
        for c in review_queue.pending()
    ]


@app.get("/staff/cases/{reference}", response_model=CaseView)
def staff_case(reference: str) -> CaseView:
    try:
        case = review_queue.get(reference)
    except CaseAlreadyReviewed:
        raise HTTPException(status_code=409, detail="A decision has already been recorded for this case.") from None
    except CaseNotFound:
        raise HTTPException(status_code=404, detail="Case not found or expired.") from None
    return CaseView(
        reference=reference,
        received_at=case.received_at_utc,
        sheet=case.sheet,
        customer_description=case.customer_description,
        text_sent_to_ai=case.text_sent_to_ai,
    )


@app.post(
    "/staff/cases/{reference}/review",
    status_code=201,
    response_model=ReviewRecord,
    dependencies=[Depends(enforce_staff_rate_limit)],
)
def staff_review(reference: str, review: ReviewRequest, recorder: ReviewRecorder = Depends(get_recorder)) -> ReviewRecord:
    try:
        record = review_queue.complete(reference, review)
    except CaseAlreadyReviewed:
        raise HTTPException(status_code=409, detail="A decision has already been recorded for this case.") from None
    except CaseNotFound:
        raise HTTPException(status_code=404, detail="Case not found or expired.") from None
    recorder.append(record)
    log_review(record)
    return record
