"""Fake extraction provider for automated tests only (NFR-06). Not shipped with the app."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from app.llm.base import PromptPayload, ProviderError

MockResponse = dict[str, Any] | str | Exception


def default_extraction(**overrides: Any) -> dict[str, Any]:
    """A valid ROUTINE-style extraction, optionally overridden per test."""
    data: dict[str, Any] = {
        "systems": ["CLIMATE_CONTROL"],
        "symptoms": ["air conditioning not blowing cold"],
        "warning_indicators": [],
        "missing_information_questions": ["When did the problem start?"],
        "staff_summary": "Customer reports the air conditioning is not cold.",
        "is_ambiguous": False,
        "is_contradictory": False,
        "is_unsupported": False,
        "possible_safety_concern": False,
    }
    data.update(overrides)
    return data


class MockProvider:
    """Returns a fixed response (dict -> JSON, str -> raw text, Exception -> raised).

    ``responder`` may instead compute a response from the payload. Every
    payload is recorded in ``calls`` so tests can inspect outbound data.
    """

    def __init__(
        self,
        response: MockResponse | None = None,
        responder: Callable[[PromptPayload], MockResponse] | None = None,
        model_id: str = "mock-extractor-v1",
    ) -> None:
        self._response = default_extraction() if response is None else response
        self._responder = responder
        self.model_id = model_id
        self.calls: list[PromptPayload] = []

    def extract(self, payload: PromptPayload) -> str:
        self.calls.append(payload)
        result = self._responder(payload) if self._responder else self._response
        if isinstance(result, ProviderError):
            raise result  # keep the original message so tests can check it never leaks
        if isinstance(result, Exception):
            raise ProviderError("mock provider failure") from result
        if isinstance(result, dict):
            return json.dumps(result)
        return result
