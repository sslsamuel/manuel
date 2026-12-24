"""FastAPI application exposing POST /intake (FR-09).

Run locally:  uv run uvicorn app.main:app --reload --no-access-log
(--no-access-log: uvicorn's access log records client IP addresses; the
metadata-only audit log in app/audit.py replaces it.)
"""

from __future__ import annotations

import time
from functools import lru_cache
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.audit import configure_logging, log_intake, log_rejection
from app.config import Settings, load_dotenv
from app.llm.base import ExtractionProvider
from app.llm.prompt import PROMPT_VERSION
from app.pipeline import process_intake
from app.schemas import IntakeRequest, PreparationSheet

configure_logging()

app = FastAPI(
    title="Manuel AI",
    version="0.1.0",
    description="Human-supervised vehicle intake PoC. All outputs are provisional and require staff approval.",
)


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


@app.post("/intake", response_model=PreparationSheet)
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
