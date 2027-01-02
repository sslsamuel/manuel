"""Provider-agnostic interface for structured extraction.

Routing logic depends only on this interface, so a provider can be swapped by
writing a new adapter (NFR-07) and tests can inject a mock (NFR-06).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.schemas import ProviderErrorType


@dataclass(frozen=True)
class PromptPayload:
    """Exactly what is sent to the external provider (the outbound payload).

    Instructions and untrusted customer data are kept in separate fields
    (NFR-02): instructions go in the provider's system-instruction channel,
    customer data only in ``user_content``.
    """

    system_instruction: str
    user_content: str


@dataclass(frozen=True)
class ProviderResponse:
    """Raw model text plus token counts, when the provider reports them (G4, D-022)."""

    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class ProviderError(Exception):
    """Any provider failure. Messages are internal only and never shown to clients or logged;
    only ``error_type`` (a fixed list) is recorded (D-022)."""

    def __init__(self, message: str, error_type: ProviderErrorType = ProviderErrorType.OTHER) -> None:
        super().__init__(message)
        self.error_type = error_type


class ExtractionProvider(Protocol):
    model_id: str

    def extract(self, payload: PromptPayload) -> ProviderResponse:
        """Return the raw model text (expected to be JSON) and token counts. Raise ProviderError on failure."""
        ...
