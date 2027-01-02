"""Staff review: queue, decisions, records, retention and pages (FR-10, NFR-01, NFR-10, D-018..D-020)."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.audit import AUDIT_LOGGER_NAME, REVIEW_FIELDS
from app.main import SECURITY_HEADERS, STAFF_WRITES_PER_MINUTE
from app.pipeline import process_intake
from app.resources import CLARIFICATION_RESOURCE, RESOURCE_OPTIONS
from app.review import CaseAlreadyReviewed, CaseNotFound, Decision, ReviewQueue, ReviewRecorder, ReviewRequest
from app.schemas import Route
from tests.conftest import make_request
from tests.fakes import MockProvider, default_extraction

BASE = {"make": "Ford", "model": "Focus"}
PII_DESCRIPTION = "Air con stopped blowing cold. My name is Jane Smith, call 07700 900123, reg AB12 CDE."
SECRETS = ["Jane Smith", "07700 900123", "AB12 CDE", "Air con stopped blowing cold"]
STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


def submit(client: TestClient, description: str) -> str:
    resp = client.post("/intake", json={**BASE, "description": description})
    assert resp.status_code == 201, resp.text
    return resp.json()["reference"]


def review(client: TestClient, ref: str, **body: object):  # type: ignore[no-untyped-def]
    return client.post(f"/staff/cases/{ref}/review", json=body)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def sheet_for(description: str, provider: MockProvider | None = None):  # type: ignore[no-untyped-def]
    return process_intake(make_request(description), provider or MockProvider())


# --- Queue behaviour and retention (D-019) -----------------------------------------------


def test_queue_orders_urgent_first_then_oldest() -> None:
    clock = FakeClock()
    queue = ReviewQueue(clock=clock)
    routine = sheet_for("The air conditioning is not cold")
    clock.now = 1
    urgent = sheet_for("Brake pedal feels spongy")
    clock.now = 2
    unclear = sheet_for("An odd noise somewhere", MockProvider(default_extraction(systems=[], is_ambiguous=True)))
    for s in (routine, urgent, unclear):
        queue.add(s, "text", None)
    assert [c.sheet.route for c in queue.pending()] == [
        Route.URGENT_MANUAL_REVIEW,
        Route.MORE_INFORMATION_NEEDED,
        Route.ROUTINE_DIAGNOSTIC,
    ]


def test_cases_expire_after_24_hours() -> None:
    clock = FakeClock()
    queue = ReviewQueue(clock=clock)
    sheet = sheet_for("The air conditioning is not cold")
    queue.add(sheet, "original text", None)
    clock.now = 24 * 3600 - 1
    assert queue.get(sheet.request_id)
    clock.now = 24 * 3600 + 1
    with pytest.raises(CaseNotFound):
        queue.get(sheet.request_id)
    assert len(queue) == 0


def test_queue_size_is_bounded_oldest_evicted() -> None:
    queue = ReviewQueue(max_cases=3, clock=FakeClock())
    sheets = [sheet_for("The air conditioning is not cold") for _ in range(4)]
    for s in sheets:
        queue.add(s, "t", None)
    assert len(queue) == 3
    with pytest.raises(CaseNotFound):
        queue.get(sheets[0].request_id)


def test_decision_deletes_case_text_and_blocks_second_decision() -> None:
    queue = ReviewQueue(clock=FakeClock())
    sheet = sheet_for("The air conditioning is not cold")
    queue.add(sheet, "original text", None)
    queue.complete(sheet.request_id, ReviewRequest(decision=Decision.APPROVED))
    assert len(queue) == 0
    with pytest.raises(CaseAlreadyReviewed):
        queue.complete(sheet.request_id, ReviewRequest(decision=Decision.APPROVED))
    with pytest.raises(CaseAlreadyReviewed):
        queue.get(sheet.request_id)


# --- Decision validation -------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {"decision": "APPROVED"},
        {"decision": "EDITED", "final_route": "URGENT_MANUAL_REVIEW"},
        {"decision": "EDITED", "final_slot_minutes": 90},
        {"decision": "EDITED", "corrected_systems": ["BRAKES", "TYRES_WHEELS"]},
        {"decision": "EDITED", "final_resource": RESOURCE_OPTIONS[0]},
        {"decision": "REJECTED", "rejection_reason": "SUSPECTED_ABUSE"},
    ],
)
def test_valid_decisions(body: dict) -> None:
    ReviewRequest(**body)


@pytest.mark.parametrize(
    "body",
    [
        {"decision": "APPROVED", "final_route": "ROUTINE_DIAGNOSTIC"},  # approval with edits
        {"decision": "EDITED"},  # edit without changes
        {"decision": "EDITED", "final_slot_minutes": 45},  # slot not an option
        {"decision": "EDITED", "final_resource": "Bob's mate down the road"},  # free text resource
        {"decision": "EDITED", "corrected_systems": ["BRAKES", "BRAKES"]},  # duplicates
        {"decision": "EDITED", "corrected_systems": ["FLUX_CAPACITOR"]},
        {"decision": "REJECTED"},  # rejection without reason
        {"decision": "REJECTED", "rejection_reason": "OTHER", "final_route": "ROUTINE_DIAGNOSTIC"},
        {"decision": "APPROVED", "note": "customer is Jane Smith"},  # no free-text fields exist
        {"decision": "MAYBE"},
    ],
)
def test_invalid_decisions_rejected(body: dict) -> None:
    with pytest.raises(ValidationError):
        ReviewRequest(**body)


# --- Staff API ----------------------------------------------------------------------------


def test_queue_endpoint_lists_cases_without_text(client: TestClient) -> None:
    ref = submit(client, PII_DESCRIPTION)
    resp = client.get("/staff/queue")
    assert [item["reference"] for item in resp.json()] == [ref]
    assert set(resp.json()[0]) == {"reference", "received_at", "route", "make", "model", "follow_up_answered", "ai_unavailable"}
    for secret in SECRETS:
        assert secret not in resp.text


def test_case_view_shows_original_and_text_sent_to_ai(client: TestClient, mock_provider: MockProvider) -> None:
    ref = submit(client, PII_DESCRIPTION)
    view = client.get(f"/staff/cases/{ref}").json()
    assert view["customer_description"] == PII_DESCRIPTION  # staff see the original (D-019)
    assert "07700 900123" not in view["text_sent_to_ai"]  # ...and exactly what the AI received
    assert view["text_sent_to_ai"] in mock_provider.calls[0].user_content


def test_urgent_case_view_shows_nothing_sent_to_ai(client: TestClient) -> None:
    view = client.get(f"/staff/cases/{submit(client, 'Brake pedal feels spongy')}").json()
    assert view["text_sent_to_ai"] is None


def test_approve_records_metadata_only(client: TestClient, recorder: ReviewRecorder) -> None:
    ref = submit(client, PII_DESCRIPTION)
    resp = review(client, ref, decision="APPROVED")
    assert resp.status_code == 201
    stored = recorder.path.read_text()
    record = json.loads(stored.strip())
    assert record["request_id"] == ref and record["decision"] == "APPROVED"
    assert record["route_changed"] is False and record["final_route"] == record["original_route"]
    for secret in SECRETS:
        assert secret not in stored


def test_staff_can_downgrade_urgent_case_and_it_is_recorded(client: TestClient, recorder: ReviewRecorder) -> None:
    ref = submit(client, "Brake pedal feels spongy")
    resp = review(client, ref, decision="EDITED", final_route="ROUTINE_DIAGNOSTIC", final_slot_minutes=60)
    record = resp.json()
    assert record["original_route"] == "URGENT_MANUAL_REVIEW" and record["final_route"] == "ROUTINE_DIAGNOSTIC"
    assert record["route_changed"] is True and record["slot_changed"] is True


def test_edit_with_corrected_systems(client: TestClient) -> None:
    ref = submit(client, "The air conditioning is not cold")
    record = review(client, ref, decision="EDITED", corrected_systems=["ELECTRICAL"], final_resource=CLARIFICATION_RESOURCE).json()
    assert record["systems_corrected"] is True and record["corrected_systems"] == ["ELECTRICAL"]
    assert record["resource_changed"] is True


def test_reject_with_reason(client: TestClient) -> None:
    ref = submit(client, "The air conditioning is not cold")
    record = review(client, ref, decision="REJECTED", rejection_reason="SERVICE_NOT_OFFERED").json()
    assert record["decision"] == "REJECTED" and record["rejection_reason"] == "SERVICE_NOT_OFFERED"


def test_review_errors(client: TestClient) -> None:
    ref = submit(client, "The air conditioning is not cold")
    assert review(client, ref, decision="REJECTED").status_code == 422
    assert review(client, ref, decision="APPROVED", note="hi").status_code == 422
    assert review(client, "not-a-real-reference", decision="APPROVED").status_code == 404
    assert review(client, ref, decision="APPROVED").status_code == 201
    assert review(client, ref, decision="APPROVED").status_code == 409  # one decision per case
    assert client.get(f"/staff/cases/{ref}").status_code == 409
    assert client.get("/staff/queue").json() == []


def test_staff_writes_rate_limited(client: TestClient) -> None:
    for _ in range(STAFF_WRITES_PER_MINUTE):
        review(client, "unknown", decision="APPROVED")
    assert review(client, "unknown", decision="APPROVED").status_code == 429


def test_review_logged_with_allowlisted_fields_only(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    ref = submit(client, PII_DESCRIPTION)
    client.get(f"/staff/cases/{ref}")
    review(client, ref, decision="APPROVED")
    events = [json.loads(r.getMessage()) for r in caplog.records if r.name == AUDIT_LOGGER_NAME]
    review_event = [e for e in events if e["event"] == "review"][0]
    assert set(review_event) == REVIEW_FIELDS
    for secret in SECRETS:
        assert secret not in caplog.text


def test_attacker_chosen_paths_not_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    client.get("/jane.doe@example.com")
    client.get("/staff/cases/jane.doe@example.com")
    assert "jane.doe@example.com" not in caplog.text


def test_options_match_server_enums(client: TestClient) -> None:
    options = client.get("/options").json()
    assert options["resources"] == list(RESOURCE_OPTIONS)
    assert {r["value"] for r in options["routes"]} == {r.value for r in Route}
    assert set(options["reason_text"]) >= {"SAFETY_BRAKING_IMPAIRMENT", "MODEL_SAFETY_FLAG"}


# --- Pages and browser-side safety ---------------------------------------------------------


@pytest.mark.parametrize("path", ["/", "/staff", "/static/staff.js", "/static/customer.js", "/static/styles.css"])
def test_pages_served_with_security_headers(client: TestClient, path: str) -> None:
    resp = client.get(path)
    assert resp.status_code == 200
    for name, value in SECURITY_HEADERS.items():
        assert resp.headers[name] == value


def test_content_security_policy_blocks_inline_code_and_framing(client: TestClient) -> None:
    # Expected values are written out here, not read from SECURITY_HEADERS, so a weakened policy fails.
    csp = client.get("/staff").headers["Content-Security-Policy"]
    directives = dict(d.strip().split(" ", 1) for d in csp.split(";") if d.strip())
    assert directives["default-src"] == "'self'"
    assert directives["script-src"] == "'self'"
    assert directives["style-src"] == "'self'"
    assert directives["frame-ancestors"] == "'none'"
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp


def test_api_responses_also_carry_security_headers(client: TestClient) -> None:
    assert client.get("/staff/queue").headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("path", ["/static/../.env", "/static/%2e%2e/.env", "/static/../app/config.py"])
def test_static_files_cannot_escape_directory(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("script", ["staff.js", "customer.js"])
def test_page_scripts_never_use_html_injection_sinks(script: str) -> None:
    """Untrusted customer text and model output must be inserted as text (OWASP LLM05)."""
    source = (STATIC / script).read_text()
    sinks = re.compile(r"\.(innerHTML|outerHTML)\s*\+?=|insertAdjacentHTML\s*\(|document\.write\s*\(|\beval\s*\(|new\s+Function\s*\(")
    assert sinks.findall(source) == []


@pytest.mark.parametrize("page", ["customer.html", "staff.html"])
def test_pages_have_no_inline_scripts_or_styles(page: str) -> None:
    """Required for the Content-Security-Policy (script-src/style-src 'self') to work."""
    html = (STATIC / page).read_text()
    assert "<script>" not in html and "style=" not in html and "onclick" not in html.lower()


def test_customer_form_fields_are_labelled() -> None:
    html = (STATIC / "customer.html").read_text()
    for field in ("make", "model", "year", "mileage", "description"):
        assert f'<label for="{field}"' in html
