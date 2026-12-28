"""Intake pipeline: safety screen -> redaction -> extraction -> gates -> sheet.

Order is the safety argument:
1. Deterministic red-flag screen first; a match returns URGENT_MANUAL_REVIEW
   and the model is never called (FR-03, D-006).
2. PII redaction before anything leaves the process (FR-04).
3. Model output is strictly validated; any failure abstains (FR-06).
4. Deterministic gates and resource mapping decide the route (FR-07, FR-08).
The model can raise a safety concern (escalation only) but can never lower a
route or choose a resource (D-008).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.extraction import ExtractionInvalid, ExtractionPolicyViolation, parse_extraction
from app.llm.base import ExtractionProvider, ProviderError
from app.llm.prompt import build_prompt
from app.pii import redact
from app.resources import CLARIFICATION_RESOURCE, URGENT_RESOURCE, map_resources, standard_slot_minutes
from app.safety import screen
from app.schemas import (
    ExtractionResult,
    IntakeRequest,
    PreparationSheet,
    ReasonCode,
    Route,
    VehicleSummary,
)

URGENT_QUESTIONS = [
    "Staff: contact the customer promptly to decide whether the vehicle should be driven or recovered.",
]
DEFAULT_CLARIFICATION_QUESTIONS = [
    "Which part of the vehicle does the problem seem to come from?",
    "When does it happen (e.g. starting, braking, turning, at speed)?",
    "When did it start, and is it getting worse?",
]


@dataclass(frozen=True)
class _Outcome:
    route: Route
    reasons: list[ReasonCode]
    extraction: ExtractionResult | None = None
    ai_used: bool = False


@dataclass(frozen=True)
class IntakeOutcome:
    """Sheet plus what staff need to see alongside it (held in memory only, D-019)."""

    sheet: PreparationSheet
    text_sent_to_ai: str | None  # redacted description actually sent, or None if the model was not called


def run_intake(request: IntakeRequest, provider: ExtractionProvider | None) -> IntakeOutcome:
    """Run the full pipeline."""
    request_id = str(uuid.uuid4())
    safety = screen(request)
    redaction = redact(request.description)

    if safety.is_red_flag:
        outcome = _Outcome(Route.URGENT_MANUAL_REVIEW, list(safety.reason_codes))
    else:
        outcome = _extract_and_route(request, redaction.text, provider)

    sheet = _build_sheet(request_id, request, outcome, list(redaction.redacted_types), provider)
    return IntakeOutcome(sheet=sheet, text_sent_to_ai=redaction.text if outcome.ai_used else None)


def process_intake(request: IntakeRequest, provider: ExtractionProvider | None) -> PreparationSheet:
    """Run the full pipeline and return a provisional preparation sheet."""
    return run_intake(request, provider).sheet


def _extract_and_route(request: IntakeRequest, redacted_text: str, provider: ExtractionProvider | None) -> _Outcome:
    if provider is None:
        return _Outcome(Route.MORE_INFORMATION_NEEDED, [ReasonCode.PROVIDER_NOT_CONFIGURED])
    try:
        raw = provider.extract(build_prompt(request, redacted_text))
    except ProviderError:
        return _Outcome(Route.MORE_INFORMATION_NEEDED, [ReasonCode.PROVIDER_ERROR], ai_used=True)
    try:
        extraction = parse_extraction(raw)
    except ExtractionInvalid:
        return _Outcome(Route.MORE_INFORMATION_NEEDED, [ReasonCode.MODEL_OUTPUT_INVALID], ai_used=True)
    except ExtractionPolicyViolation:
        return _Outcome(Route.MORE_INFORMATION_NEEDED, [ReasonCode.MODEL_OUTPUT_POLICY_VIOLATION], ai_used=True)
    return _apply_gates(extraction)


def _apply_gates(extraction: ExtractionResult) -> _Outcome:
    """Deterministic completeness gate (FR-07). The model's flags are inputs, not decisions."""
    if extraction.possible_safety_concern:
        return _Outcome(Route.URGENT_MANUAL_REVIEW, [ReasonCode.MODEL_SAFETY_FLAG], extraction, ai_used=True)

    reasons: list[ReasonCode] = []
    if extraction.is_unsupported:
        reasons.append(ReasonCode.UNSUPPORTED_REQUEST)
    if extraction.is_contradictory:
        reasons.append(ReasonCode.CONTRADICTORY_INFORMATION)
    if extraction.is_ambiguous:
        reasons.append(ReasonCode.AMBIGUOUS_DESCRIPTION)
    if not extraction.systems:
        reasons.append(ReasonCode.NO_SUPPORTED_SYSTEM)
    if reasons:
        return _Outcome(Route.MORE_INFORMATION_NEEDED, reasons, extraction, ai_used=True)

    return _Outcome(Route.ROUTINE_DIAGNOSTIC, [ReasonCode.SUPPORTED_SYSTEM_IDENTIFIED], extraction, ai_used=True)


def _build_sheet(
    request_id: str,
    request: IntakeRequest,
    outcome: _Outcome,
    redactions: list[str],
    provider: ExtractionProvider | None,
) -> PreparationSheet:
    extraction = outcome.extraction
    model_questions = list(extraction.missing_information_questions) if extraction else []

    slot: int | None = None  # urgent and clarification cases: staff decide after contacting the customer
    if outcome.route is Route.URGENT_MANUAL_REVIEW:
        resources = [URGENT_RESOURCE]
        questions = URGENT_QUESTIONS + model_questions
    elif outcome.route is Route.ROUTINE_DIAGNOSTIC:
        assert extraction is not None
        resources = map_resources(extraction.systems)
        slot = standard_slot_minutes(extraction.systems)
        questions = model_questions
    else:
        resources = [CLARIFICATION_RESOURCE]
        questions = model_questions or list(DEFAULT_CLARIFICATION_QUESTIONS)

    return PreparationSheet(
        request_id=request_id,
        route=outcome.route,
        reason_codes=outcome.reasons,
        vehicle=VehicleSummary(
            make=request.make,
            model=request.model,
            year=request.year,
            mileage=request.mileage,
            warning_lights=request.warning_lights,
        ),
        extraction=extraction,
        provisional_resources=resources,
        provisional_slot_minutes=slot,
        missing_information_questions=questions,
        redactions_applied=redactions,
        ai_used=outcome.ai_used,
        model_id=provider.model_id if (provider is not None and outcome.ai_used) else None,
    )
