"""FastAPI application exposing POST /intake (FR-09).

Run locally:  uv run uvicorn app.main:app --reload
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import Settings, load_dotenv
from app.llm.base import ExtractionProvider
from app.pipeline import process_intake
from app.schemas import IntakeRequest, PreparationSheet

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


@app.exception_handler(RequestValidationError)
async def sanitised_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Return field locations and error types only: never echo submitted values (NFR-05, NFR-01)."""
    errors = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "error": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "Invalid request", "errors": errors})


@app.post("/intake", response_model=PreparationSheet)
def intake(request: IntakeRequest, provider: ExtractionProvider | None = Depends(get_provider)) -> PreparationSheet:
    return process_intake(request, provider)
