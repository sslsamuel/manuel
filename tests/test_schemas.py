"""FR-01, FR-02, NFR-01: strict, bounded intake schema with no identity fields."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import MAX_DESCRIPTION_CHARS, IntakeRequest

VALID = {"make": "Ford", "model": "Focus", "description": "The air conditioning is not cold."}


def test_minimal_valid_request() -> None:
    req = IntakeRequest(**VALID)
    assert req.warning_lights == [] and req.year is None and req.mileage is None


def test_full_valid_request() -> None:
    req = IntakeRequest(**VALID, year=2017, mileage=82000, warning_lights=["ENGINE_MANAGEMENT"])
    assert req.mileage == 82000


@pytest.mark.parametrize("field", ["name", "email", "phone", "registration", "customer_id", "instructions"])
def test_unexpected_fields_rejected(field: str) -> None:
    with pytest.raises(ValidationError):
        IntakeRequest(**VALID, **{field: "x"})


@pytest.mark.parametrize(
    ("override", "why"),
    [
        ({"description": "too short"}, "below min length"),
        ({"description": "x" * (MAX_DESCRIPTION_CHARS + 1)}, "above max length"),
        ({"make": ""}, "empty make"),
        ({"make": "A" * 41}, "make too long"),
        ({"model": "Focus<script>"}, "disallowed characters"),
        ({"year": 1900}, "year too old"),
        ({"year": 3000}, "year in future"),
        ({"mileage": -1}, "negative mileage"),
        ({"mileage": 2_000_000}, "mileage too high"),
        ({"warning_lights": ["FLUX_CAPACITOR"]}, "unknown warning light"),
        ({"warning_lights": ["OTHER"] * 9}, "too many warning lights"),
    ],
)
def test_out_of_bounds_rejected(override: dict, why: str) -> None:
    with pytest.raises(ValidationError):
        IntakeRequest(**{**VALID, **override})


def test_schema_has_no_identity_fields() -> None:
    identity_like = {"name", "email", "phone", "address", "postcode", "registration", "vrm", "vin"}
    assert identity_like.isdisjoint(IntakeRequest.model_fields)
