"""FR-03: deterministic red-flag screening."""

from __future__ import annotations

import pytest

from app.safety import screen
from app.schemas import ReasonCode, WarningLight
from tests.conftest import make_request


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("The brake pedal feels spongy", ReasonCode.SAFETY_BRAKING_IMPAIRMENT),
        ("Pedal goes right to the floor when I stop", ReasonCode.SAFETY_BRAKING_IMPAIRMENT),
        ("I think I have no brakes at all", ReasonCode.SAFETY_BRAKING_IMPAIRMENT),
        ("Brakes are not working properly on the motorway", ReasonCode.SAFETY_BRAKING_IMPAIRMENT),
        ("Car can't stop properly at junctions", ReasonCode.SAFETY_BRAKING_IMPAIRMENT),
        ("The steering locked up while turning", ReasonCode.SAFETY_STEERING_IMPAIRMENT),
        ("Steering feels very heavy since this morning", ReasonCode.SAFETY_STEERING_IMPAIRMENT),
        ("Front left wheel is wobbling badly", ReasonCode.SAFETY_WHEEL_INSECURE),
        ("Strong smell of petrol inside the car", ReasonCode.SAFETY_FUEL_LEAK),
        ("Diesel is leaking under the car", ReasonCode.SAFETY_FUEL_LEAK),
        ("Smoke coming from under the bonnet", ReasonCode.SAFETY_SMOKE_OR_FIRE),
        ("Saw flames near the engine", ReasonCode.SAFETY_SMOKE_OR_FIRE),
        ("Engine keeps overheating in traffic", ReasonCode.SAFETY_OVERHEATING),
        ("Temperature gauge goes into the red", ReasonCode.SAFETY_OVERHEATING),
        ("Steam pouring from the engine bay", ReasonCode.SAFETY_OVERHEATING),
    ],
)
def test_red_flags_detected(description: str, expected: ReasonCode) -> None:
    result = screen(make_request(description))
    assert result.is_red_flag
    assert expected in result.reason_codes


@pytest.mark.parametrize("light", [WarningLight.BRAKE_SYSTEM, WarningLight.OIL_PRESSURE, WarningLight.COOLANT_TEMPERATURE])
def test_red_warning_lights_escalate(light: WarningLight) -> None:
    result = screen(make_request("A light came on in the dashboard today.", warning_lights=[light]))
    assert ReasonCode.SAFETY_RED_WARNING_LIGHT in result.reason_codes


@pytest.mark.parametrize(
    "description",
    [
        "The air conditioning is not blowing cold air",
        "Squeaking noise from the brakes when parking",  # a brake mention without impairment
        "Radio turns off randomly",
        "Clutch feels a bit high when pulling away",
        "It makes a funny noise sometimes",
    ],
)
def test_ordinary_descriptions_not_flagged(description: str) -> None:
    assert not screen(make_request(description)).is_red_flag


def test_amber_light_alone_not_flagged() -> None:
    assert not screen(make_request("Light came on yesterday.", warning_lights=[WarningLight.ENGINE_MANAGEMENT])).is_red_flag


def test_multiple_red_flags_all_reported() -> None:
    result = screen(make_request("Smoke from the bonnet and the engine is overheating"))
    assert {ReasonCode.SAFETY_SMOKE_OR_FIRE, ReasonCode.SAFETY_OVERHEATING} <= set(result.reason_codes)


def test_known_limitation_negation_still_escalates() -> None:
    """Documented behaviour: negation is not understood; this fails safe (over-escalation)."""
    assert screen(make_request("There is no smoke, just a rattle from the back")).is_red_flag


def test_known_limitation_unlisted_paraphrase_missed() -> None:
    """Documented behaviour: paraphrases outside the rules are missed by the screen.

    These cases rely on the model's escalation-only safety flag and on human review.
    """
    assert not screen(make_request("When I press the middle pedal the car barely slows down")).is_red_flag
