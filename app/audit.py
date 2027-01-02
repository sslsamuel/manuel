"""Metadata-only audit logging (NFR-01).

Every log event is built from an explicit ALLOWLIST of non-identifying fields.
Free text (descriptions, extracted symptoms, summaries) and submitted values
are never logged: a field that is not on the allowlist cannot be emitted.

Third-party HTTP client loggers are raised to WARNING so request details are
not written at INFO level by libraries.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from app.schemas import PreparationSheet

if TYPE_CHECKING:
    from app.review import IncidentRecord, ReviewRecord

AUDIT_LOGGER_NAME = "manuel.audit"
audit_logger = logging.getLogger(AUDIT_LOGGER_NAME)

INTAKE_FIELDS: frozenset[str] = frozenset(
    {
        "event",
        "ts",
        "request_id",
        "route",
        "reason_codes",
        "ai_used",
        "model_id",
        "prompt_version",
        "latency_ms",
        "redaction_types",
        "description_chars",
        "follow_up_questions_offered",
        "provider_error_type",
        "input_tokens",
        "output_tokens",
    }
)
# Customer follow-up (D-023): counts and routes only, never the questions or answers.
FOLLOW_UP_FIELDS: frozenset[str] = frozenset(
    {
        "event",
        "ts",
        "request_id",
        "route_before",
        "route",
        "reason_codes",
        "ai_used",
        "model_id",
        "prompt_version",
        "latency_ms",
        "redaction_types",
        "questions_offered",
        "answers_given",
        "answer_chars",
        "provider_error_type",
        "input_tokens",
        "output_tokens",
    }
)
REJECTION_FIELDS: frozenset[str] = frozenset({"event", "ts", "path", "status", "errors"})
INTERNAL_ERROR_FIELDS: frozenset[str] = frozenset({"event", "ts", "path", "status", "error_type", "error_id"})
REVIEW_FIELDS: frozenset[str] = frozenset(
    {
        "event",
        "ts",
        "request_id",
        "review_id",
        "decision",
        "original_route",
        "final_route",
        "route_changed",
        "resource_changed",
        "slot_changed",
        "systems_corrected",
        "rejection_reason",
        "follow_up_answered",
        "safety_escalation",
    }
)
# Failed staff sign-in (D-026): never the username, password or client address.
AUTH_FIELDS: frozenset[str] = frozenset({"event", "ts", "path", "reason"})
# Safety incident register (D-024): staff escalated a case to urgent. Metadata only.
INCIDENT_FIELDS: frozenset[str] = frozenset(
    {
        "event",
        "ts",
        "incident_type",
        "request_id",
        "review_id",
        "original_route",
        "original_reason_codes",
        "ai_used",
        "model_id",
        "prompt_version",
        "corrected_systems",
        "follow_up_answered",
    }
)

_NOISY_LIBRARY_LOGGERS = ("httpx", "httpx2", "httpcore", "google_genai", "google.auth", "urllib3")


def configure_logging() -> None:
    """Idempotently attach a stdout JSON-lines handler to the audit logger."""
    if not any(getattr(h, "_manuel_audit", False) for h in audit_logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        handler._manuel_audit = True  # type: ignore[attr-defined]
        audit_logger.addHandler(handler)
    audit_logger.setLevel(logging.INFO)
    for name in _NOISY_LIBRARY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


def _emit(event: dict[str, Any], allowed: frozenset[str]) -> dict[str, Any]:
    unexpected = set(event) - allowed
    if unexpected:  # programming error: fail closed rather than log an unvetted field
        raise ValueError(f"audit event contains non-allowlisted fields: {sorted(unexpected)}")
    audit_logger.info(json.dumps(event, sort_keys=True))
    return event


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _provider_fields(sheet: PreparationSheet, input_tokens: int | None, output_tokens: int | None) -> dict[str, Any]:
    """Failure type from a fixed list (never the message) and token counts (G4, D-022)."""
    return {
        "provider_error_type": sheet.provider_error_type.value if sheet.provider_error_type else None,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
    }


def log_intake(
    sheet: PreparationSheet,
    latency_ms: int,
    prompt_version: str,
    description_chars: int,
    follow_up_questions_offered: int = 0,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> dict[str, Any]:
    return _emit(
        {
            "event": "intake",
            "ts": _now(),
            "request_id": sheet.request_id,
            "route": sheet.route.value,
            "reason_codes": [code.value for code in sheet.reason_codes],
            "ai_used": sheet.ai_used,
            "model_id": sheet.model_id,
            "prompt_version": prompt_version if sheet.ai_used else None,
            "latency_ms": latency_ms,
            "redaction_types": list(sheet.redactions_applied),
            "description_chars": description_chars,
            "follow_up_questions_offered": follow_up_questions_offered,
            **_provider_fields(sheet, input_tokens, output_tokens),
        },
        INTAKE_FIELDS,
    )


def log_follow_up(
    sheet: PreparationSheet,
    route_before: str,
    latency_ms: int,
    prompt_version: str,
    questions_offered: int,
    answers: list[str | None],
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> dict[str, Any]:
    """Log a customer follow-up: how many answers and how long, never their text (D-023)."""
    return _emit(
        {
            "event": "follow_up",
            "ts": _now(),
            "request_id": sheet.request_id,
            "route_before": route_before,
            "route": sheet.route.value,
            "reason_codes": [code.value for code in sheet.reason_codes],
            "ai_used": sheet.ai_used,
            "model_id": sheet.model_id,
            "prompt_version": prompt_version if sheet.ai_used else None,
            "latency_ms": latency_ms,
            "redaction_types": list(sheet.redactions_applied),
            "questions_offered": questions_offered,
            "answers_given": sum(1 for a in answers if a),
            "answer_chars": sum(len(a) for a in answers if a),
            **_provider_fields(sheet, input_tokens, output_tokens),
        },
        FOLLOW_UP_FIELDS,
    )


def log_rejection(path: str, status: int, errors: list[dict[str, str]]) -> dict[str, Any]:
    """Log a rejected request: field names and error types only, never values."""
    safe_errors = [{"field": e["field"], "error": e["error"]} for e in errors]
    return _emit({"event": "request_rejected", "ts": _now(), "path": path, "status": status, "errors": safe_errors}, REJECTION_FIELDS)


def log_internal_error(path: str, error_type: str, error_id: str) -> dict[str, Any]:
    """Log an unexpected failure by exception TYPE only: exception messages can contain data."""
    return _emit(
        {"event": "internal_error", "ts": _now(), "path": path, "status": 500, "error_type": error_type, "error_id": error_id},
        INTERNAL_ERROR_FIELDS,
    )


def log_review(record: ReviewRecord) -> dict[str, Any]:
    """Log a staff decision (metadata only; mirrors the stored review record)."""
    return _emit(
        {
            "event": "review",
            "ts": _now(),
            "request_id": record.request_id,
            "review_id": record.review_id,
            "decision": record.decision.value,
            "original_route": record.original_route.value,
            "final_route": record.final_route.value,
            "route_changed": record.route_changed,
            "resource_changed": record.resource_changed,
            "slot_changed": record.slot_changed,
            "systems_corrected": record.systems_corrected,
            "rejection_reason": record.rejection_reason.value if record.rejection_reason else None,
            "follow_up_answered": record.follow_up_answered,
            "safety_escalation": record.safety_escalation,
        },
        REVIEW_FIELDS,
    )


def log_incident(incident: IncidentRecord) -> dict[str, Any]:
    """Log a safety incident (D-024): what the automated checks said, never any text."""
    return _emit(
        {
            "event": "safety_incident",
            "ts": _now(),
            "incident_type": incident.incident_type,
            "request_id": incident.request_id,
            "review_id": incident.review_id,
            "original_route": incident.original_route.value,
            "original_reason_codes": [code.value for code in incident.original_reason_codes],
            "ai_used": incident.ai_used,
            "model_id": incident.model_id,
            "prompt_version": incident.prompt_version,
            "corrected_systems": [s.value for s in incident.corrected_systems] if incident.corrected_systems else None,
            "follow_up_answered": incident.follow_up_answered,
        },
        INCIDENT_FIELDS,
    )


def log_auth_failed(path: str, reason: str) -> dict[str, Any]:
    """Log a refused staff request: reason is MISSING, WRONG, LOCKED_OUT or NOT_CONFIGURED (D-026)."""
    return _emit({"event": "auth_failed", "ts": _now(), "path": path, "reason": reason}, AUTH_FIELDS)

