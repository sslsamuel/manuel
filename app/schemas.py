"""Strict data contracts for intake input, model output and the preparation sheet.

All models forbid unexpected fields. The intake schema deliberately has no
identity or contact fields (NFR-01): Manuel AI never needs to know who the
customer is to prepare a workshop sheet.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator

from app.text import normalise_text

MAX_DESCRIPTION_CHARS = 1000
MIN_DESCRIPTION_CHARS = 10
# Customer follow-up (D-023): at most this many questions are shown, one round only.
MAX_CUSTOMER_QUESTIONS = 3
MAX_FOLLOW_UP_ANSWER_CHARS = 300


class Route(StrEnum):
    URGENT_MANUAL_REVIEW = "URGENT_MANUAL_REVIEW"
    ROUTINE_DIAGNOSTIC = "ROUTINE_DIAGNOSTIC"
    MORE_INFORMATION_NEEDED = "MORE_INFORMATION_NEEDED"


class ReasonCode(StrEnum):
    # Deterministic safety screen (FR-03)
    SAFETY_BRAKING_IMPAIRMENT = "SAFETY_BRAKING_IMPAIRMENT"
    SAFETY_STEERING_IMPAIRMENT = "SAFETY_STEERING_IMPAIRMENT"
    SAFETY_WHEEL_INSECURE = "SAFETY_WHEEL_INSECURE"
    SAFETY_FUEL_LEAK = "SAFETY_FUEL_LEAK"
    SAFETY_SMOKE_OR_FIRE = "SAFETY_SMOKE_OR_FIRE"
    SAFETY_OVERHEATING = "SAFETY_OVERHEATING"
    SAFETY_RED_WARNING_LIGHT = "SAFETY_RED_WARNING_LIGHT"
    # Model-raised escalation (escalation only, never de-escalation; D-008)
    MODEL_SAFETY_FLAG = "MODEL_SAFETY_FLAG"
    # Abstention / completeness gate (FR-06, FR-07)
    PROVIDER_NOT_CONFIGURED = "PROVIDER_NOT_CONFIGURED"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    MODEL_OUTPUT_INVALID = "MODEL_OUTPUT_INVALID"
    MODEL_OUTPUT_POLICY_VIOLATION = "MODEL_OUTPUT_POLICY_VIOLATION"
    UNSUPPORTED_REQUEST = "UNSUPPORTED_REQUEST"
    CONTRADICTORY_INFORMATION = "CONTRADICTORY_INFORMATION"
    AMBIGUOUS_DESCRIPTION = "AMBIGUOUS_DESCRIPTION"
    NO_SUPPORTED_SYSTEM = "NO_SUPPORTED_SYSTEM"
    # Routine path (FR-08)
    SUPPORTED_SYSTEM_IDENTIFIED = "SUPPORTED_SYSTEM_IDENTIFIED"


class WarningLight(StrEnum):
    ENGINE_MANAGEMENT = "ENGINE_MANAGEMENT"
    BRAKE_SYSTEM = "BRAKE_SYSTEM"
    ABS = "ABS"
    OIL_PRESSURE = "OIL_PRESSURE"
    COOLANT_TEMPERATURE = "COOLANT_TEMPERATURE"
    BATTERY_CHARGING = "BATTERY_CHARGING"
    AIRBAG = "AIRBAG"
    TYRE_PRESSURE = "TYRE_PRESSURE"
    POWER_STEERING = "POWER_STEERING"
    GLOW_PLUG = "GLOW_PLUG"
    DPF = "DPF"
    OTHER = "OTHER"


class ProviderErrorType(StrEnum):
    """Why the AI call failed, from a fixed list (D-022). Never the provider's message text."""

    TIMEOUT = "TIMEOUT"
    CONNECTION = "CONNECTION"
    RATE_LIMITED = "RATE_LIMITED"
    AUTH = "AUTH"
    SERVER_ERROR = "SERVER_ERROR"
    CLIENT_ERROR = "CLIENT_ERROR"
    EMPTY_OR_BLOCKED = "EMPTY_OR_BLOCKED"
    OTHER = "OTHER"


class VehicleSystem(StrEnum):
    """Vehicle systems the PoC supports. Anything else is 'unsupported'."""

    BRAKES = "BRAKES"
    STEERING_SUSPENSION = "STEERING_SUSPENSION"
    ENGINE = "ENGINE"
    COOLING = "COOLING"
    ELECTRICAL = "ELECTRICAL"
    CLIMATE_CONTROL = "CLIMATE_CONTROL"
    EXHAUST_EMISSIONS = "EXHAUST_EMISSIONS"
    TRANSMISSION_CLUTCH = "TRANSMISSION_CLUTCH"
    TYRES_WHEELS = "TYRES_WHEELS"
    LIGHTING = "LIGHTING"


VehicleName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9 \-]*$"),
]


class IntakeRequest(BaseModel):
    """Customer intake (FR-01, FR-02). No identity or contact fields by design."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    make: VehicleName
    model: VehicleName
    year: int | None = Field(default=None, ge=1950, le=date.today().year + 1)
    mileage: int | None = Field(default=None, ge=0, le=500_000)
    warning_lights: list[WarningLight] = Field(default_factory=list, max_length=8)
    # Normalised BEFORE length checks, so the limits apply to the canonical text (D-017).
    description: Annotated[
        str,
        BeforeValidator(lambda v: normalise_text(v) if isinstance(v, str) else v),
        Field(min_length=MIN_DESCRIPTION_CHARS, max_length=MAX_DESCRIPTION_CHARS),
    ]


ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class ExtractionResult(BaseModel):
    """Constrained structure the model must return (FR-05, FR-06).

    The model only structures what the customer said. It has no field for
    route, urgency, diagnosis or booking: those are not its decision.
    """

    model_config = ConfigDict(extra="forbid")

    systems: list[VehicleSystem] = Field(max_length=4)
    symptoms: list[ShortText] = Field(max_length=8)
    warning_indicators: list[ShortText] = Field(max_length=6)
    missing_information_questions: list[ShortText] = Field(max_length=5)
    staff_summary: str = Field(min_length=1, max_length=400)
    is_ambiguous: bool
    is_contradictory: bool
    is_unsupported: bool
    possible_safety_concern: bool


class VehicleSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    make: str
    model: str
    year: int | None
    mileage: int | None
    warning_lights: list[WarningLight]


LIMITATIONS: tuple[str, ...] = (
    "Provisional preparation sheet only: not a diagnosis, safety assessment or booking.",
    "A garage employee must approve, edit or reject this sheet before any operational decision.",
    "Safety rules are limited proof-of-concept controls; no rule match does not mean the vehicle is safe.",
    "AI-extracted content may be incomplete or wrong and must be checked against the customer's account.",
)


class PreparationSheet(BaseModel):
    """Provisional preparation sheet for staff review (FR-09)."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    route: Route
    reason_codes: list[ReasonCode]
    vehicle: VehicleSummary
    extraction: ExtractionResult | None
    provisional_resources: list[str]
    # Garage-defined standard assessment slot (D-020); not a repair-time prediction.
    provisional_slot_minutes: int | None
    missing_information_questions: list[str]
    redactions_applied: list[str]
    ai_used: bool
    model_id: str | None
    provider_error_type: ProviderErrorType | None = None  # set only with PROVIDER_ERROR (D-022)
    limitations: list[str] = Field(default_factory=lambda: list(LIMITATIONS))
    human_approval_required: Literal[True] = True


class FollowUpRequest(BaseModel):
    """Customer answers to the follow-up questions (FR-13, D-023).

    One optional answer per question shown, in the same order. Answers are untrusted
    text: normalised like the description (D-017) before the length check, and at
    least one must be non-empty.
    """

    model_config = ConfigDict(extra="forbid")

    answers: list[str | None] = Field(min_length=1, max_length=MAX_CUSTOMER_QUESTIONS)

    @field_validator("answers")
    @classmethod
    def _normalise_answers(cls, answers: list[str | None]) -> list[str | None]:
        cleaned: list[str | None] = []
        for answer in answers:
            text = normalise_text(answer).strip() if answer is not None else ""
            if len(text) > MAX_FOLLOW_UP_ANSWER_CHARS:
                raise ValueError(f"each answer must be at most {MAX_FOLLOW_UP_ANSWER_CHARS} characters")
            cleaned.append(text or None)
        if not any(cleaned):
            raise ValueError("at least one answer is required")
        return cleaned
