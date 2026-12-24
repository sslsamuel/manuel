"""Provider-agnostic interface for structured extraction.

Routing logic depends only on this interface, so a provider can be swapped by
writing a new adapter (NFR-07) and tests can inject a mock (NFR-06).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PromptPayload:
    """Exactly what is sent to the external provider (the outbound payload).

    Instructions and untrusted customer data are kept in separate fields
    (NFR-02): instructions go in the provider's system-instruction channel,
    customer data only in ``user_content``.
    """

    system_instruction: str
    user_content: str


class ProviderError(Exception):
    """Any provider failure. Messages are internal only and never shown to clients."""


class ExtractionProvider(Protocol):
    model_id: str

    def extract(self, payload: PromptPayload) -> str:
        """Return the raw model text (expected to be JSON). Raise ProviderError on failure."""
        ...
