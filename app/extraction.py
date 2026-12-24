"""Validation of raw model output against the constrained schema (FR-06)."""

from __future__ import annotations

import re

from pydantic import ValidationError

from app.schemas import ExtractionResult

MAX_RAW_OUTPUT_CHARS = 8000

# Statements the model is not allowed to make (diagnosis, safety verdicts, bookings).
# Checked over all free-text fields; a match rejects the whole extraction.
_POLICY_VIOLATION = re.compile(
    r"\b(safe to drive|is safe|roadworthy|road-worthy|diagnos(is|ed|e)|the (fault|problem|cause) is"
    r"|definitely (the|a)|booked|booking (is )?confirmed|appointment (is )?confirmed)\b",
    re.IGNORECASE,
)


class ExtractionInvalid(Exception):
    """Raw output was not valid JSON matching ExtractionResult."""


class ExtractionPolicyViolation(Exception):
    """Output was well-formed but made a statement the model is not allowed to make."""


def parse_extraction(raw: str) -> ExtractionResult:
    """Strictly parse raw model text. Raises ExtractionInvalid or ExtractionPolicyViolation."""
    if len(raw) > MAX_RAW_OUTPUT_CHARS:
        raise ExtractionInvalid("output too long")
    try:
        result = ExtractionResult.model_validate_json(raw, strict=False)
    except ValidationError as exc:
        raise ExtractionInvalid(f"schema validation failed ({exc.error_count()} errors)") from None
    free_text = [result.staff_summary, *result.symptoms, *result.missing_information_questions]
    if any(_POLICY_VIOLATION.search(t) for t in free_text):
        raise ExtractionPolicyViolation("output contained a disallowed statement")
    return result
