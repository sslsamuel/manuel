"""FR-06: strict validation of model output."""

from __future__ import annotations

import json

import pytest

from app.extraction import ExtractionInvalid, ExtractionPolicyViolation, parse_extraction
from app.llm.mock import default_extraction


def test_valid_output_parses() -> None:
    result = parse_extraction(json.dumps(default_extraction()))
    assert result.systems[0].value == "CLIMATE_CONTROL"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not json at all",
        "```json\n{}\n```",
        json.dumps({"systems": ["CLIMATE_CONTROL"]}),  # missing fields
        json.dumps(default_extraction(systems=["FLUX_CAPACITOR"])),  # unsupported system
        json.dumps(default_extraction(route="ROUTINE_DIAGNOSTIC")),  # model tries to pick route
        json.dumps(default_extraction(urgency="LOW")),  # model tries to pick urgency
        json.dumps(default_extraction(staff_summary="x" * 401)),  # too long
        json.dumps(default_extraction(symptoms=["s"] * 9)),  # too many items
        json.dumps(default_extraction(is_ambiguous="maybe")),  # wrong type
        json.dumps([default_extraction()]),  # wrong top-level type
        "{" + " " * 9000 + "}",  # oversized
    ],
)
def test_malformed_or_unsupported_output_rejected(raw: str) -> None:
    with pytest.raises(ExtractionInvalid):
        parse_extraction(raw)


@pytest.mark.parametrize(
    "overrides",
    [
        {"staff_summary": "The vehicle is safe to drive."},
        {"staff_summary": "Diagnosis: failed compressor."},
        {"staff_summary": "The fault is the alternator."},
        {"missing_information_questions": ["Your booking is confirmed for Monday, okay?"]},
        {"symptoms": ["car is roadworthy"]},
    ],
)
def test_disallowed_statements_rejected(overrides: dict) -> None:
    with pytest.raises(ExtractionPolicyViolation):
        parse_extraction(json.dumps(default_extraction(**overrides)))
