"""Staff review: decisions, in-memory review queue and non-identifying records (FR-10).

Retention (D-019): a pending case — preparation sheet, the customer's original
description and the text sent to the AI — is held in server memory only. It is
deleted when a decision is recorded, after 24 hours, or when the queue limit is
exceeded (oldest first), and is lost on restart. Only the review record, which
contains no free text, is written to disk.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.resources import RESOURCE_OPTIONS, SLOT_OPTIONS
from app.schemas import PreparationSheet, ReasonCode, Route, VehicleSystem

ROUTE_PRIORITY = {Route.URGENT_MANUAL_REVIEW: 0, Route.MORE_INFORMATION_NEEDED: 1, Route.ROUTINE_DIAGNOSTIC: 2}


class Decision(StrEnum):
    APPROVED = "APPROVED"
    EDITED = "EDITED"
    REJECTED = "REJECTED"


class RejectionReason(StrEnum):
    """Why the garage declines the case (D-025). Errors in the sheet are fixed with Edit instead:
    wrong system -> corrected systems; missed safety issue -> route to urgent (an incident, D-024);
    not enough information -> route to more information."""

    NOT_A_VEHICLE_ISSUE = "NOT_A_VEHICLE_ISSUE"
    SERVICE_NOT_OFFERED = "SERVICE_NOT_OFFERED"
    DUPLICATE = "DUPLICATE"
    SUSPECTED_ABUSE = "SUSPECTED_ABUSE"
    OTHER = "OTHER"


class ReviewRequest(BaseModel):
    """A staff decision. Every value is a fixed choice: there is no free-text field."""

    model_config = ConfigDict(extra="forbid")

    decision: Decision
    final_route: Route | None = None
    final_resource: str | None = Field(default=None, max_length=120)
    final_slot_minutes: int | None = None
    corrected_systems: list[VehicleSystem] | None = Field(default=None, max_length=4)
    rejection_reason: RejectionReason | None = None

    @model_validator(mode="after")
    def _check_combination(self) -> ReviewRequest:
        edits = (self.final_route, self.final_resource, self.final_slot_minutes, self.corrected_systems)
        if self.final_resource is not None and self.final_resource not in RESOURCE_OPTIONS:
            raise ValueError("final_resource must be one of the garage's resources")
        if self.final_slot_minutes is not None and self.final_slot_minutes not in SLOT_OPTIONS:
            raise ValueError(f"final_slot_minutes must be one of {SLOT_OPTIONS}")
        if self.corrected_systems is not None and len(set(self.corrected_systems)) != len(self.corrected_systems):
            raise ValueError("corrected_systems must not repeat")
        if self.decision is Decision.APPROVED and (any(e is not None for e in edits) or self.rejection_reason):
            raise ValueError("an approval cannot include edits or a rejection reason")
        if self.decision is Decision.EDITED and (all(e is None for e in edits) or self.rejection_reason):
            raise ValueError("an edit must change at least one field and cannot include a rejection reason")
        if self.decision is Decision.REJECTED and (self.rejection_reason is None or any(e is not None for e in edits)):
            raise ValueError("a rejection needs a reason and cannot include edits")
        return self


class ReviewRecord(BaseModel):
    """What is persisted: decision metadata only — no description, extracted text or identity."""

    model_config = ConfigDict(extra="forbid")

    review_id: str
    request_id: str
    ts: str
    decision: Decision
    original_route: Route
    final_route: Route
    route_changed: bool
    resource_changed: bool
    slot_changed: bool
    systems_corrected: bool
    corrected_systems: list[VehicleSystem] | None
    rejection_reason: RejectionReason | None
    original_reason_codes: list[ReasonCode]
    ai_used: bool
    model_id: str | None
    follow_up_answered: bool = False  # the customer answered follow-up questions before the decision (D-023)
    # Staff raised a routine / more-information case to urgent: the rules and the AI both missed
    # something a human judged urgent (safety false negative, 001 risk R1). Logged as an incident (D-024).
    safety_escalation: bool = False


class IncidentRecord(BaseModel):
    """Safety incident register entry (D-024): metadata only, no description, answers or identity."""

    model_config = ConfigDict(extra="forbid")

    incident_type: Literal["STAFF_ESCALATED_TO_URGENT"] = "STAFF_ESCALATED_TO_URGENT"
    review_id: str
    request_id: str
    ts: str
    original_route: Route
    original_reason_codes: list[ReasonCode]
    ai_used: bool
    model_id: str | None
    prompt_version: str | None
    corrected_systems: list[VehicleSystem] | None
    follow_up_answered: bool


def build_incident(record: ReviewRecord, prompt_version: str) -> IncidentRecord | None:
    """An incident only when staff escalated the route to urgent."""
    if not record.safety_escalation:
        return None
    return IncidentRecord(
        review_id=record.review_id,
        request_id=record.request_id,
        ts=record.ts,
        original_route=record.original_route,
        original_reason_codes=record.original_reason_codes,
        ai_used=record.ai_used,
        model_id=record.model_id,
        prompt_version=prompt_version if record.ai_used else None,
        corrected_systems=record.corrected_systems,
        follow_up_answered=record.follow_up_answered,
    )


def build_record(sheet: PreparationSheet, review: ReviewRequest, follow_up_answered: bool = False) -> ReviewRecord:
    final_route = review.final_route or sheet.route
    return ReviewRecord(
        review_id=str(uuid.uuid4()),
        request_id=sheet.request_id,
        ts=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        decision=review.decision,
        original_route=sheet.route,
        final_route=final_route,
        route_changed=final_route is not sheet.route,
        resource_changed=review.final_resource is not None and review.final_resource not in sheet.provisional_resources,
        slot_changed=review.final_slot_minutes is not None and review.final_slot_minutes != sheet.provisional_slot_minutes,
        systems_corrected=review.corrected_systems is not None,
        corrected_systems=review.corrected_systems,
        rejection_reason=review.rejection_reason,
        original_reason_codes=sheet.reason_codes,
        ai_used=sheet.ai_used,
        model_id=sheet.model_id,
        follow_up_answered=follow_up_answered,
        safety_escalation=final_route is Route.URGENT_MANUAL_REVIEW and sheet.route is not Route.URGENT_MANUAL_REVIEW,
    )


# --- In-memory queue ------------------------------------------------------------------


@dataclass(frozen=True)
class PendingCase:
    sheet: PreparationSheet
    customer_description: str
    text_sent_to_ai: str | None
    received_at: float  # monotonic clock, for expiry
    received_at_utc: str
    # Customer follow-up (D-023): questions shown to the customer, whether the single round
    # has been used, and the answers (free text: held in memory only, like the description).
    follow_up_questions: tuple[str, ...] = ()
    follow_up_used: bool = False
    follow_up_answers: tuple[str | None, ...] | None = None


class CaseNotFound(Exception):
    """Unknown, expired or evicted reference."""


class CaseAlreadyReviewed(Exception):
    """A decision has already been recorded for this reference."""


class FollowUpNotAvailable(Exception):
    """No follow-up questions were offered for this case, or the single round was already used."""


class FollowUpAnswerMismatch(Exception):
    """The number of answers does not match the number of questions shown."""


class ReviewQueue:
    def __init__(
        self,
        max_cases: int = 200,
        ttl_seconds: float = 24 * 3600,
        clock: Callable[[], float] = time.monotonic,
        max_remembered_reviews: int = 10_000,
    ) -> None:
        self.max_cases = max_cases
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._cases: OrderedDict[str, PendingCase] = OrderedDict()  # insertion order = oldest first
        self._reviewed: OrderedDict[str, None] = OrderedDict()  # references only, to answer 409
        self._max_remembered_reviews = max_remembered_reviews
        self._lock = threading.Lock()

    def add(
        self,
        sheet: PreparationSheet,
        customer_description: str,
        text_sent_to_ai: str | None,
        follow_up_questions: list[str] | None = None,
    ) -> None:
        with self._lock:
            self._expire()
            self._cases[sheet.request_id] = PendingCase(
                sheet=sheet,
                customer_description=customer_description,
                text_sent_to_ai=text_sent_to_ai,
                received_at=self._clock(),
                received_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                follow_up_questions=tuple(follow_up_questions or ()),
            )
            while len(self._cases) > self.max_cases:
                self._cases.popitem(last=False)  # evict oldest

    def pending(self) -> list[PendingCase]:
        """Urgent first, then more-information, then routine; oldest first within each."""
        with self._lock:
            self._expire()
            cases = list(self._cases.values())
        return sorted(cases, key=lambda c: (ROUTE_PRIORITY[c.sheet.route], c.received_at))

    def get(self, reference: str) -> PendingCase:
        with self._lock:
            self._expire()
            if reference in self._reviewed:
                raise CaseAlreadyReviewed(reference)
            case = self._cases.get(reference)
        if case is None:
            raise CaseNotFound(reference)
        return case

    def claim_follow_up(self, reference: str, answer_count: int) -> PendingCase:
        """Reserve the single follow-up round atomically, before the (slow) model call.

        Raises CaseAlreadyReviewed, CaseNotFound, FollowUpNotAvailable or FollowUpAnswerMismatch.
        """
        with self._lock:
            self._expire()
            if reference in self._reviewed:
                raise CaseAlreadyReviewed(reference)
            case = self._cases.get(reference)
            if case is None:
                raise CaseNotFound(reference)
            if not case.follow_up_questions or case.follow_up_used:
                raise FollowUpNotAvailable(reference)
            if answer_count != len(case.follow_up_questions):
                raise FollowUpAnswerMismatch(reference)
            claimed = replace(case, follow_up_used=True)
            self._cases[reference] = claimed
            return claimed

    def apply_follow_up(
        self, reference: str, sheet: PreparationSheet, text_sent_to_ai: str | None, answers: list[str | None]
    ) -> None:
        """Replace the sheet with the re-run result. Fails if staff decided while the model was running."""
        with self._lock:
            if reference in self._reviewed:
                raise CaseAlreadyReviewed(reference)
            case = self._cases.get(reference)
            if case is None:
                raise CaseNotFound(reference)
            self._cases[reference] = replace(
                case, sheet=sheet, text_sent_to_ai=text_sent_to_ai, follow_up_answers=tuple(answers)
            )

    def complete(self, reference: str, review: ReviewRequest) -> ReviewRecord:
        """Record a decision and delete the case (its text is gone after this)."""
        with self._lock:
            self._expire()
            if reference in self._reviewed:
                raise CaseAlreadyReviewed(reference)
            case = self._cases.pop(reference, None)
            if case is None:
                raise CaseNotFound(reference)
            self._reviewed[reference] = None
            while len(self._reviewed) > self._max_remembered_reviews:
                self._reviewed.popitem(last=False)
        return build_record(case.sheet, review, follow_up_answered=case.follow_up_answers is not None)

    def clear(self) -> None:
        with self._lock:
            self._cases.clear()
            self._reviewed.clear()

    def __len__(self) -> int:
        return len(self._cases)

    def _expire(self) -> None:
        cutoff = self._clock() - self.ttl_seconds
        while self._cases:
            oldest_ref, oldest = next(iter(self._cases.items()))
            if oldest.received_at > cutoff:
                break
            del self._cases[oldest_ref]


class ReviewRecorder:
    """Appends metadata-only records (reviews, incidents) as JSON lines (data/ is gitignored)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def append(self, record: BaseModel) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record.model_dump(mode="json"), sort_keys=True)
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

