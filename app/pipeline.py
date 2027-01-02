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

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from app.extraction import ExtractionInvalid, ExtractionPolicyViolation, parse_extraction
from app.llm.base import ExtractionProvider, ProviderError
from app.llm.prompt import build_prompt
from app.pii import redact
from app.resources import CLARIFICATION_RESOURCE, URGENT_RESOURCE, map_resources, standard_slot_minutes
from app.safety import screen, screen_text
from app.schemas import (
    ExtractionResult,
    MAX_CUSTOMER_QUESTIONS,
    IntakeRequest,
    PreparationSheet,
    ProviderErrorType,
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


# Customer follow-up (D-023): questions are only offered when the description was unclear,
# never for urgent, routine, unsupported (e.g. injection attempts) or AI-failure cases.
_FOLLOW_UP_REASONS = frozenset(
    {ReasonCode.AMBIGUOUS_DESCRIPTION, ReasonCode.CONTRADICTORY_INFORMATION, ReasonCode.NO_SUPPORTED_SYSTEM}
)
# Defence in depth for data minimisation: a question that asks for personal or contact
# details is never shown to the customer (staff still see it on the sheet).
_PERSONAL_DETAIL_REQUEST = re.compile(
    r"\b(name|phone|mobile|telephone|e-?mail|address|post\s?code|contact|registration|reg\b|number plate"
    r"|licen[cs]e plate|card|bank|account|password|date of birth)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _Outcome:
    route: Route
    reasons: list[ReasonCode]
    extraction: ExtractionResult | None = None
    ai_used: bool = False
    provider_error_type: ProviderErrorType | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class IntakeOutcome:
    """Sheet plus what staff need to see alongside it (held in memory only, D-019)."""

    sheet: PreparationSheet
    text_sent_to_ai: str | None  # redacted text actually sent, or None if the model was not called
    follow_up_questions: list[str] = field(default_factory=list)  # shown to the customer (D-023)
    input_tokens: int | None = None  # token counts for monitoring and cost (G4, D-022); logged, not shown
    output_tokens: int | None = None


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
    return IntakeOutcome(
        sheet=sheet,
        text_sent_to_ai=redaction.text if outcome.ai_used else None,
        follow_up_questions=customer_follow_up_questions(sheet),
        input_tokens=outcome.input_tokens,
        output_tokens=outcome.output_tokens,
    )


def customer_follow_up_questions(sheet: PreparationSheet) -> list[str]:
    """Questions to show the customer: only for unclear descriptions, at most 3, no personal-detail requests."""
    if sheet.route is not Route.MORE_INFORMATION_NEEDED or sheet.extraction is None:
        return []
    if not set(sheet.reason_codes) <= _FOLLOW_UP_REASONS:
        return []
    safe = [q for q in sheet.extraction.missing_information_questions if not _PERSONAL_DETAIL_REQUEST.search(q)]
    return safe[:MAX_CUSTOMER_QUESTIONS]


def format_follow_up(questions: Sequence[str], answers: Sequence[str | None]) -> str:
    """Question/answer pairs as plain text; unanswered questions are left out."""
    return "\n".join(f"Q: {q}\nA: {a}" for q, a in zip(questions, answers, strict=True) if a)


def run_follow_up(
    request: IntakeRequest,
    request_id: str,
    questions: Sequence[str],
    answers: Sequence[str | None],
    provider: ExtractionProvider | None,
) -> IntakeOutcome:
    """Re-run the pipeline with the customer's follow-up answers (FR-13, D-023). One round only.

    The answers get the same treatment as the description: the safety rules run on them
    first (a red flag routes to urgent without calling the model), then redaction, then
    extraction with the answers in a separate untrusted-data block, then the same gates.
    Only the answers are screened, not the model-written questions, so a question such
    as "Do the brakes feel spongy?" cannot trigger a rule by itself.
    """
    answer_safety = screen_text("\n".join(a for a in answers if a))
    description_redaction = redact(request.description)
    follow_up_redaction = redact(format_follow_up(questions, answers))
    redacted_types = list(dict.fromkeys([*description_redaction.redacted_types, *follow_up_redaction.redacted_types]))

    if answer_safety.is_red_flag:
        outcome = _Outcome(Route.URGENT_MANUAL_REVIEW, list(answer_safety.reason_codes))
    else:
        outcome = _extract_and_route(request, description_redaction.text, provider, follow_up_redaction.text)

    sheet = _build_sheet(request_id, request, outcome, redacted_types, provider)
    sent = f"{description_redaction.text}\n\nFollow-up answers:\n{follow_up_redaction.text}"
    return IntakeOutcome(
        sheet=sheet,
        text_sent_to_ai=sent if outcome.ai_used else None,
        input_tokens=outcome.input_tokens,
        output_tokens=outcome.output_tokens,
    )


def process_intake(request: IntakeRequest, provider: ExtractionProvider | None) -> PreparationSheet:
    """Run the full pipeline and return a provisional preparation sheet."""
    return run_intake(request, provider).sheet


def _extract_and_route(
    request: IntakeRequest,
    redacted_text: str,
    provider: ExtractionProvider | None,
    redacted_follow_up: str | None = None,
) -> _Outcome:
    if provider is None:
        return _Outcome(Route.MORE_INFORMATION_NEEDED, [ReasonCode.PROVIDER_NOT_CONFIGURED])
    try:
        response = provider.extract(build_prompt(request, redacted_text, redacted_follow_up))
    except ProviderError as exc:
        return _Outcome(
            Route.MORE_INFORMATION_NEEDED, [ReasonCode.PROVIDER_ERROR], ai_used=True, provider_error_type=exc.error_type
        )
    tokens = {"input_tokens": response.input_tokens, "output_tokens": response.output_tokens}
    try:
        extraction = parse_extraction(response.text)
    except ExtractionInvalid:
        return _Outcome(Route.MORE_INFORMATION_NEEDED, [ReasonCode.MODEL_OUTPUT_INVALID], ai_used=True, **tokens)
    except ExtractionPolicyViolation:
        return _Outcome(
            Route.MORE_INFORMATION_NEEDED, [ReasonCode.MODEL_OUTPUT_POLICY_VIOLATION], ai_used=True, **tokens
        )
    return replace(_apply_gates(extraction), **tokens)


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
        provider_error_type=outcome.provider_error_type,
    )
