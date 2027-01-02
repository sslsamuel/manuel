"""Gemini adapter (Google AI Studio API) for structured extraction (FR-05).

Network access lives only here. Failures of any kind are converted to
``ProviderError`` with a generic message, so provider details, request content
and credentials never propagate to API responses or logs (NFR-03, NFR-05).
"""

from __future__ import annotations

from typing import Any

from google import genai
from google.genai import errors, types

from app.llm.base import PromptPayload, ProviderError, ProviderResponse
from app.schemas import ProviderErrorType, VehicleSystem

_SHORT_TEXT = {"type": "string", "maxLength": 160}

# JSON schema sent to the provider to constrain generation. The response is
# still re-validated locally with Pydantic: provider-side constraints are not
# trusted on their own.
RESPONSE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "systems": {"type": "array", "items": {"type": "string", "enum": [s.value for s in VehicleSystem]}, "maxItems": 4},
        "symptoms": {"type": "array", "items": _SHORT_TEXT, "maxItems": 8},
        "warning_indicators": {"type": "array", "items": _SHORT_TEXT, "maxItems": 6},
        "missing_information_questions": {"type": "array", "items": _SHORT_TEXT, "maxItems": 5},
        "staff_summary": {"type": "string", "maxLength": 400},
        "is_ambiguous": {"type": "boolean"},
        "is_contradictory": {"type": "boolean"},
        "is_unsupported": {"type": "boolean"},
        "possible_safety_concern": {"type": "boolean"},
    },
    "required": [
        "systems",
        "symptoms",
        "warning_indicators",
        "missing_information_questions",
        "staff_summary",
        "is_ambiguous",
        "is_contradictory",
        "is_unsupported",
        "possible_safety_concern",
    ],
    "additionalProperties": False,
}


class GeminiProvider:
    def __init__(
        self,
        api_key: str,
        model_id: str,
        timeout_seconds: float = 20.0,
        max_attempts: int = 2,
        max_output_tokens: int = 2048,
    ) -> None:
        if not api_key:
            raise ValueError("Gemini API key is required")
        self.model_id = model_id
        self.timeout_ms = int(timeout_seconds * 1000)
        self.max_attempts = max_attempts
        self.max_output_tokens = max_output_tokens
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=self.timeout_ms,  # milliseconds
                retry_options=types.HttpRetryOptions(attempts=self.max_attempts),  # bounded retries
            ),
        )

    def extract(self, payload: PromptPayload) -> str:
        try:
            response = self._client.models.generate_content(
                model=self.model_id,
                contents=payload.user_content,
                config=types.GenerateContentConfig(
                    system_instruction=payload.system_instruction,
                    temperature=0.0,
                    max_output_tokens=self.max_output_tokens,
                    response_mime_type="application/json",
                    response_json_schema=RESPONSE_JSON_SCHEMA,
                ),
            )
        except Exception as exc:  # noqa: BLE001 - deliberately broad: any failure -> safe abstention
            raise ProviderError(f"provider call failed ({type(exc).__name__})", classify_error(exc)) from None
        try:
            text = response.text
        except Exception:  # noqa: BLE001 - e.g. a blocked response: treat like no text
            text = None
        if not text:
            raise ProviderError("provider returned no text", ProviderErrorType.EMPTY_OR_BLOCKED)
        return ProviderResponse(text=text, **_token_counts(response))


# Transport errors are recognised by class name, because the SDK may use either httpx or
# httpx2 and wraps some errors; walking the cause chain finds the underlying one.
_TIMEOUT_NAMES = frozenset({"TimeoutException", "TimeoutError"})
_CONNECTION_NAMES = frozenset({"ConnectError", "NetworkError", "TransportError", "SSLError", "ConnectionError"})


def classify_error(exc: BaseException) -> ProviderErrorType:
    """Map an SDK/transport exception to a fixed error type. Inspects types and status codes only."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, errors.APIError):
            code = current.code or 0
            if code == 429:
                return ProviderErrorType.RATE_LIMITED
            if code in (401, 403) or current.status == "UNAUTHENTICATED" or "API_KEY_INVALID" in str(current.details):
                return ProviderErrorType.AUTH
            if code >= 500:
                return ProviderErrorType.SERVER_ERROR
            if code >= 400:
                return ProviderErrorType.CLIENT_ERROR
        names = {cls.__name__ for cls in type(current).__mro__}
        if names & _TIMEOUT_NAMES:
            return ProviderErrorType.TIMEOUT
        if names & _CONNECTION_NAMES:
            return ProviderErrorType.CONNECTION
        current = current.__cause__ or current.__context__
    return ProviderErrorType.OTHER


def _token_counts(response: Any) -> dict[str, int | None]:
    """Input and output tokens from the response metadata (output includes any thinking tokens)."""
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return {"input_tokens": None, "output_tokens": None}
    output_parts = [usage.candidates_token_count, usage.thoughts_token_count]
    return {
        "input_tokens": usage.prompt_token_count,
        "output_tokens": sum(p for p in output_parts if p) if any(p is not None for p in output_parts) else None,
    }
