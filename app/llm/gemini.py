"""Gemini adapter (Google AI Studio API) for structured extraction (FR-05).

Network access lives only here. Failures of any kind are converted to
``ProviderError`` with a generic message, so provider details, request content
and credentials never propagate to API responses or logs (NFR-03, NFR-05).
"""

from __future__ import annotations

from typing import Any

from google import genai
from google.genai import types

from app.llm.base import PromptPayload, ProviderError
from app.schemas import VehicleSystem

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
            raise ProviderError(f"provider call failed ({type(exc).__name__})") from None
        text = response.text
        if not text:
            raise ProviderError("provider returned no text")
        return text
