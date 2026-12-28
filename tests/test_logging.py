"""NFR-01: logs contain allowlisted metadata only; synthetic PII and free text never appear."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.audit import AUDIT_LOGGER_NAME, INTAKE_FIELDS, REJECTION_FIELDS, _emit, configure_logging
from app.llm.base import ProviderError
from tests.fakes import MockProvider

# Synthetic identifiers (Ofcom drama-range phone number, example.com email, fake plate/postcode).
SECRETS = ["Jane Smith", "07700 900123", "jane.doe@example.com", "AB12 CDE", "SW1A 1AA"]
DESCRIPTION = (
    "The air con stopped blowing cold last week. My name is Jane Smith, call 07700 900123 "
    "or email jane.doe@example.com. Reg AB12 CDE, I live near SW1A 1AA."
)
BASE = {"make": "Ford", "model": "Focus"}


def _audit_events(caplog: pytest.LogCaptureFixture) -> list[dict]:
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == AUDIT_LOGGER_NAME]


def _assert_nothing_sensitive(caplog: pytest.LogCaptureFixture) -> None:
    everything = caplog.text + "\n".join(r.getMessage() for r in caplog.records)
    for secret in SECRETS:
        assert secret not in everything, f"{secret!r} leaked into logs"
    # The phrase itself is not sensitive: it is a marker. If any fragment of the
    # description appears in the logs, free text is being logged, and free text
    # is where unredacted personal data can end up (see D-013).
    assert "air con stopped blowing cold" not in everything, "description text leaked into logs"


def test_intake_log_is_allowlisted_metadata_only(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)  # capture everything, from every logger
    resp = client.post("/intake", json={**BASE, "description": DESCRIPTION})
    assert resp.status_code == 201

    events = _audit_events(caplog)
    assert len(events) == 1
    event = events[0]
    assert set(event) == INTAKE_FIELDS
    assert event["request_id"] == resp.json()["reference"]
    assert event["route"] == "ROUTINE_DIAGNOSTIC"
    assert set(event["redaction_types"]) >= {"NAME", "PHONE", "EMAIL", "REGISTRATION", "POSTCODE"}
    assert event["description_chars"] == len(DESCRIPTION)
    _assert_nothing_sensitive(caplog)


def test_urgent_case_logged_without_model_fields(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    client.post("/intake", json={**BASE, "description": "Brake pedal feels spongy. Call 07700 900123."})
    event = _audit_events(caplog)[0]
    assert event["route"] == "URGENT_MANUAL_REVIEW"
    assert event["ai_used"] is False and event["model_id"] is None and event["prompt_version"] is None
    assert "07700 900123" not in caplog.text


def test_rejected_request_logs_no_values_or_attacker_field_names(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    payload = {**BASE, "description": DESCRIPTION, "email": "jane.doe@example.com", "jane.doe@example.com": "x"}
    resp = client.post("/intake", json=payload)
    assert resp.status_code == 422

    event = _audit_events(caplog)[0]
    assert set(event) == REJECTION_FIELDS
    assert {"field": "<unexpected_field>", "error": "extra_forbidden"} in event["errors"]
    _assert_nothing_sensitive(caplog)


def test_provider_error_details_not_logged(client: TestClient, caplog: pytest.LogCaptureFixture, mock_provider: MockProvider) -> None:
    """Even if a provider error message contained request data, it must not reach the logs."""
    caplog.set_level(logging.DEBUG)
    mock_provider._response = ProviderError("upstream echoed: Jane Smith 07700 900123")
    resp = client.post("/intake", json={**BASE, "description": DESCRIPTION})
    sheet = client.get(f"/staff/cases/{resp.json()['reference']}").json()["sheet"]
    assert sheet["reason_codes"] == ["PROVIDER_ERROR"]
    _assert_nothing_sensitive(caplog)


def test_non_allowlisted_field_fails_closed() -> None:
    with pytest.raises(ValueError):
        _emit({"event": "intake", "description": "free text"}, INTAKE_FIELDS)


def test_http_client_loggers_quietened() -> None:
    configure_logging()
    for name in ("httpx", "httpcore", "google_genai"):
        assert logging.getLogger(name).getEffectiveLevel() >= logging.WARNING
