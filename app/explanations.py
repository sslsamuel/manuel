"""Plain-English text for reason codes and routes, shown to staff (NFR-08).

Kept server-side so the API is the single source of truth for what each code
means; the staff page fetches these through GET /options.
"""

from __future__ import annotations

from app.schemas import ProviderErrorType, ReasonCode, Route

ROUTE_TEXT: dict[Route, str] = {
    Route.URGENT_MANUAL_REVIEW: "Urgent manual review",
    Route.ROUTINE_DIAGNOSTIC: "Routine diagnostic (provisional)",
    Route.MORE_INFORMATION_NEEDED: "More information needed",
}

REASON_TEXT: dict[ReasonCode, str] = {
    ReasonCode.SAFETY_BRAKING_IMPAIRMENT: "Safety rule: possible braking impairment",
    ReasonCode.SAFETY_STEERING_IMPAIRMENT: "Safety rule: possible steering impairment",
    ReasonCode.SAFETY_WHEEL_INSECURE: "Safety rule: wheel may be loose or insecure",
    ReasonCode.SAFETY_FUEL_LEAK: "Safety rule: possible fuel leak",
    ReasonCode.SAFETY_SMOKE_OR_FIRE: "Safety rule: smoke, fire or sparks mentioned",
    ReasonCode.SAFETY_OVERHEATING: "Safety rule: possible overheating",
    ReasonCode.SAFETY_RED_WARNING_LIGHT: "Safety rule: red warning light selected (brake, oil pressure or coolant)",
    ReasonCode.MODEL_SAFETY_FLAG: "AI flagged a possible safety concern (escalation only)",
    ReasonCode.PROVIDER_NOT_CONFIGURED: "AI not configured: needs manual handling",
    ReasonCode.PROVIDER_ERROR: "AI service unavailable or failed: needs manual handling",
    ReasonCode.MODEL_OUTPUT_INVALID: "AI response was malformed and was discarded",
    ReasonCode.MODEL_OUTPUT_POLICY_VIOLATION: "AI response made a statement it is not allowed to make and was discarded",
    ReasonCode.UNSUPPORTED_REQUEST: "Not recognised as a vehicle problem description",
    ReasonCode.CONTRADICTORY_INFORMATION: "Description contains contradictory statements",
    ReasonCode.AMBIGUOUS_DESCRIPTION: "Description too vague to identify a vehicle system",
    ReasonCode.NO_SUPPORTED_SYSTEM: "No supported vehicle system identified",
    ReasonCode.SUPPORTED_SYSTEM_IDENTIFIED: "Supported vehicle system identified",
}

# Cases where nothing AI-generated is available and staff must handle the case by hand.
AI_UNAVAILABLE_REASONS: frozenset[ReasonCode] = frozenset({ReasonCode.PROVIDER_ERROR, ReasonCode.PROVIDER_NOT_CONFIGURED})

# Why the AI call failed, in plain English for the staff banner (D-022).
PROVIDER_ERROR_TEXT: dict[ProviderErrorType, str] = {
    ProviderErrorType.TIMEOUT: "the AI service did not answer in time",
    ProviderErrorType.CONNECTION: "the AI service could not be reached",
    ProviderErrorType.RATE_LIMITED: "the AI service's usage limit was reached",
    ProviderErrorType.AUTH: "the AI service rejected the app's key",
    ProviderErrorType.SERVER_ERROR: "the AI service had an internal error",
    ProviderErrorType.CLIENT_ERROR: "the AI service refused the request",
    ProviderErrorType.EMPTY_OR_BLOCKED: "the AI service returned no usable answer",
    ProviderErrorType.OTHER: "the AI call failed for an unrecognised reason",
}

