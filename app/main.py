"""FastAPI application exposing POST /intake (FR-09).

Run locally:  uv run python -m app
(starts uvicorn on 127.0.0.1 with the access log disabled; see app/__main__.py)
"""

from __future__ import annotations

import time
import uuid
from functools import lru_cache
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.audit import configure_logging, log_intake, log_internal_error, log_rejection
from app.config import Settings, load_dotenv
from app.llm.base import ExtractionProvider
from app.llm.prompt import PROMPT_VERSION
from app.pipeline import process_intake
from app.ratelimit import SlidingWindowRateLimiter, retry_after_header
from app.schemas import IntakeRequest, PreparationSheet

# NFR-04 abuse limits. A valid intake is well under 8 KiB (description <= 1000
# characters); anything larger is rejected with 413 before it is parsed.
MAX_BODY_BYTES = 8 * 1024
INTAKE_REQUESTS_PER_MINUTE = 10

configure_logging()

app = FastAPI(
    title="Manuel AI",
    version="0.1.0",
    description="Human-supervised vehicle intake PoC. All outputs are provisional and require staff approval.",
    max_body_size=MAX_BODY_BYTES,
)

intake_rate_limiter = SlidingWindowRateLimiter(limit=INTAKE_REQUESTS_PER_MINUTE, window_seconds=60.0)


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


def enforce_intake_rate_limit(request: Request) -> None:
    """Per-client limit; the client address is used in memory only, never logged."""
    client_key = request.client.host if request.client else "unknown"
    wait = intake_rate_limiter.check(client_key)
    if wait is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again shortly.",
            headers={"Retry-After": retry_after_header(wait)},
        )


_KNOWN_FIELDS = frozenset(IntakeRequest.model_fields)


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
        path=request.url.path,
        status=422,
        errors=[{"field": _loggable_field(e["field"]), "error": e["error"]} for e in errors],
    )
    return JSONResponse(status_code=422, content={"detail": "Invalid request", "errors": errors})


@app.exception_handler(StarletteHTTPException)
async def logged_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """4xx responses raised by the app or framework (404, 405, 413, 429): log status only."""
    log_rejection(path=request.url.path, status=exc.status_code, errors=[])
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)


@app.exception_handler(Exception)
async def sanitised_internal_error(request: Request, exc: Exception) -> JSONResponse:
    """Any unexpected failure: generic message plus an error ID; no stack trace or exception text (NFR-05)."""
    error_id = str(uuid.uuid4())
    log_internal_error(path=request.url.path, error_type=type(exc).__name__, error_id=error_id)
    return JSONResponse(status_code=500, content={"detail": "Internal error", "error_id": error_id})


@app.post("/intake", response_model=PreparationSheet, dependencies=[Depends(enforce_intake_rate_limit)])
def intake(request: IntakeRequest, provider: ExtractionProvider | None = Depends(get_provider)) -> PreparationSheet:
    started = time.perf_counter()
    sheet = process_intake(request, provider)
    log_intake(
        sheet,
        latency_ms=round((time.perf_counter() - started) * 1000),
        prompt_version=PROMPT_VERSION,
        description_chars=len(request.description),
    )
    return sheet
