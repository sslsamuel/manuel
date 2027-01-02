"""Safety incident register (D-024) and decline reasons (D-025)."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.audit import AUDIT_LOGGER_NAME, INCIDENT_FIELDS, REVIEW_FIELDS
from app.llm.prompt import PROMPT_VERSION
from app.main import app, get_provider
from app.review import RejectionReason, ReviewRecorder, ReviewRequest
from tests.fakes import MockProvider, default_extraction

BASE = {"make": "Ford", "model": "Focus"}
ROUTINE = "Air conditioning is not cold any more. Call Jane Smith on 07700 900123."
VAGUE = "There is a funny noise sometimes, not sure where from."
URGENT = "Smoke coming from under the bonnet"
SECRETS = ["Jane Smith", "07700 900123", "Air conditioning is not cold", "funny noise", "bonnet"]


def submit(client: TestClient, description: str) -> str:
    resp = client.post("/intake", json={**BASE, "description": description})
    assert resp.status_code == 201, resp.text
    return resp.json()["reference"]


def review(client: TestClient, ref: str, **body: Any):  # type: ignore[no-untyped-def]
    return client.post(f"/staff/cases/{ref}/review", json=body)


def incidents(recorder: ReviewRecorder) -> list[dict[str, Any]]:
    if not recorder.path.exists():
        return []
    return [json.loads(line) for line in recorder.path.read_text().splitlines()]


def audit_events(caplog: pytest.LogCaptureFixture, event: str) -> list[dict[str, Any]]:
    found = [json.loads(r.getMessage()) for r in caplog.records if r.name == AUDIT_LOGGER_NAME]
    return [e for e in found if e["event"] == event]


# --- Incidents ---------------------------------------------------------------------------


def test_routine_case_raised_to_urgent_is_an_incident(
    client: TestClient, incident_recorder: ReviewRecorder, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    ref = submit(client, ROUTINE)
    resp = review(client, ref, decision="EDITED", final_route="URGENT_MANUAL_REVIEW", corrected_systems=["BRAKES"])
    assert resp.status_code == 201
    record = resp.json()
    assert record["safety_escalation"] is True
    [incident] = incidents(incident_recorder)
    assert incident["incident_type"] == "STAFF_ESCALATED_TO_URGENT"
    assert incident["request_id"] == ref and incident["review_id"] == record["review_id"]
    assert incident["original_route"] == "ROUTINE_DIAGNOSTIC"
    assert incident["original_reason_codes"] == ["SUPPORTED_SYSTEM_IDENTIFIED"]
    assert incident["corrected_systems"] == ["BRAKES"]
    assert (incident["ai_used"], incident["model_id"], incident["prompt_version"]) == (True, "mock-extractor-v1", PROMPT_VERSION)
    [event] = audit_events(caplog, "safety_incident")
    assert set(event) == INCIDENT_FIELDS
    assert audit_events(caplog, "review")[-1]["safety_escalation"] is True


def test_more_information_case_raised_to_urgent_is_an_incident(
    client: TestClient, incident_recorder: ReviewRecorder
) -> None:
    app.dependency_overrides[get_provider] = lambda: MockProvider(default_extraction(systems=[], is_ambiguous=True))
    ref = submit(client, VAGUE)
    review(client, ref, decision="EDITED", final_route="URGENT_MANUAL_REVIEW")
    [incident] = incidents(incident_recorder)
    assert incident["original_route"] == "MORE_INFORMATION_NEEDED"
    assert incident["corrected_systems"] is None  # systems are optional


@pytest.mark.parametrize(
    ("description", "body"),
    [
        (URGENT, {"decision": "APPROVED"}),  # already urgent
        (URGENT, {"decision": "EDITED", "final_route": "ROUTINE_DIAGNOSTIC"}),  # downgrade: over-escalation, not an incident
        (URGENT, {"decision": "EDITED", "final_route": "URGENT_MANUAL_REVIEW", "final_slot_minutes": 60}),  # stays urgent
        (ROUTINE, {"decision": "APPROVED"}),
        (ROUTINE, {"decision": "EDITED", "final_route": "MORE_INFORMATION_NEEDED"}),
        (ROUTINE, {"decision": "EDITED", "corrected_systems": ["BRAKES"]}),  # route unchanged
        (ROUTINE, {"decision": "REJECTED", "rejection_reason": "SERVICE_NOT_OFFERED"}),
    ],
    ids=["approve-urgent", "downgrade", "urgent-stays-urgent", "approve-routine", "routine-to-more-info",
         "systems-only", "decline"],
)
def test_other_decisions_are_not_incidents(
    client: TestClient, incident_recorder: ReviewRecorder, description: str, body: dict[str, Any]
) -> None:
    ref = submit(client, description)
    resp = review(client, ref, **body)
    assert resp.status_code == 201, resp.text
    assert resp.json()["safety_escalation"] is False
    assert incidents(incident_recorder) == []


def test_incident_records_contain_no_customer_text(
    client: TestClient, recorder: ReviewRecorder, incident_recorder: ReviewRecorder, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    ref = submit(client, ROUTINE)
    review(client, ref, decision="EDITED", final_route="URGENT_MANUAL_REVIEW")
    stored = incident_recorder.path.read_text() + recorder.path.read_text()
    logged = caplog.text + "\n".join(r.getMessage() for r in caplog.records)
    for secret in SECRETS:
        assert secret not in stored
        assert secret not in logged


def test_incident_follows_follow_up_flag(client: TestClient, incident_recorder: ReviewRecorder) -> None:
    app.dependency_overrides[get_provider] = lambda: MockProvider(
        default_extraction(systems=[], is_ambiguous=True, missing_information_questions=["Where is the noise?"])
    )
    ref = submit(client, VAGUE)
    assert client.post(f"/intake/{ref}/follow-up", json={"answers": ["Front"]}).status_code == 201
    review(client, ref, decision="EDITED", final_route="URGENT_MANUAL_REVIEW")
    assert incidents(incident_recorder)[0]["follow_up_answered"] is True


def test_review_log_fields_include_escalation_flag() -> None:
    assert "safety_escalation" in REVIEW_FIELDS


# --- Decline reasons ----------------------------------------------------------------------


def test_decline_reasons_are_about_the_garage_not_the_sheet(client: TestClient) -> None:
    expected = ["NOT_A_VEHICLE_ISSUE", "SERVICE_NOT_OFFERED", "DUPLICATE", "SUSPECTED_ABUSE", "OTHER"]
    assert [r.value for r in RejectionReason] == expected
    assert client.get("/options").json()["rejection_reasons"] == expected


@pytest.mark.parametrize("old_reason", ["WRONG_SYSTEM", "MISSED_SAFETY_ISSUE", "NOT_ENOUGH_INFORMATION"])
def test_sheet_error_reasons_are_no_longer_rejections(client: TestClient, old_reason: str) -> None:
    """These are fixed with Edit now (D-025): corrected systems, route to urgent, route to more information."""
    with pytest.raises(ValidationError):
        ReviewRequest(decision="REJECTED", rejection_reason=old_reason)
    ref = submit(client, ROUTINE)
    assert review(client, ref, decision="REJECTED", rejection_reason=old_reason).status_code == 422


@pytest.mark.parametrize("reason", [r.value for r in RejectionReason])
def test_every_decline_reason_is_accepted(client: TestClient, recorder: ReviewRecorder, reason: str) -> None:
    ref = submit(client, ROUTINE)
    resp = review(client, ref, decision="REJECTED", rejection_reason=reason)
    assert resp.status_code == 201
    assert json.loads(recorder.path.read_text().splitlines()[-1])["rejection_reason"] == reason
