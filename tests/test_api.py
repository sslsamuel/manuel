"""End-to-end API tests with the provider mocked (FR-09, NFR-05, D-018)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.fakes import MockProvider

BASE = {"make": "Ford", "model": "Focus", "year": 2017, "mileage": 82000}


def submit(client: TestClient, description: str, **extra: object) -> str:
    resp = client.post("/intake", json={**BASE, "description": description, **extra})
    assert resp.status_code == 201, resp.text
    return resp.json()["reference"]


def staff_sheet(client: TestClient, reference: str) -> dict:
    resp = client.get(f"/staff/cases/{reference}")
    assert resp.status_code == 200, resp.text
    return resp.json()["sheet"]


def test_customer_acknowledgement_reveals_no_route_or_ai_output(client: TestClient) -> None:
    resp = client.post("/intake", json={**BASE, "description": "Brake pedal feels spongy"})
    assert resp.status_code == 201
    body = resp.json()
    assert set(body) == {"reference", "status", "message", "safety_notice", "follow_up_questions"}
    for hidden in ("URGENT", "ROUTINE", "MORE_INFORMATION", "SAFETY_", "technician", "extraction"):
        assert hidden not in resp.text


def test_routine_end_to_end(client: TestClient) -> None:
    sheet = staff_sheet(client, submit(client, "Air conditioning is not cold any more"))
    assert sheet["route"] == "ROUTINE_DIAGNOSTIC"
    assert sheet["human_approval_required"] is True
    assert sheet["limitations"]
    assert sheet["reason_codes"] == ["SUPPORTED_SYSTEM_IDENTIFIED"]
    assert sheet["provisional_slot_minutes"] == 60


def test_urgent_end_to_end_bypasses_model(client: TestClient, mock_provider: MockProvider) -> None:
    sheet = staff_sheet(client, submit(client, "Brake pedal feels spongy"))
    assert sheet["route"] == "URGENT_MANUAL_REVIEW"
    assert sheet["provisional_slot_minutes"] is None
    assert mock_provider.calls == []


def test_unexpected_field_rejected_without_echo(client: TestClient) -> None:
    secret = "jane.doe@example.com"
    resp = client.post("/intake", json={**BASE, "description": "Air con not cold at all", "email": secret})
    assert resp.status_code == 422
    assert secret not in resp.text
    assert {"field": "email", "error": "extra_forbidden"} in resp.json()["errors"]


def test_oversized_description_rejected_without_echo(client: TestClient) -> None:
    resp = client.post("/intake", json={**BASE, "description": "A" * 1001})
    assert resp.status_code == 422
    assert "AAAA" not in resp.text


def test_every_valid_sheet_requires_human_approval(client: TestClient) -> None:
    descriptions = ["Air conditioning not cold", "Brake pedal feels spongy", "It makes a funny noise sometimes"]
    for d in descriptions:
        assert staff_sheet(client, submit(client, d + " lately."))["human_approval_required"] is True


@pytest.mark.parametrize(
    ("description", "error"),
    [
        (None, "missing"),  # field left out entirely
        ("", "too_short"),
        (" " * 12, "too_short"),
        ("\u200b" * 12 + "   ", "too_short"),  # invisible characters are removed before the length check (D-017)
    ],
    ids=["missing", "empty", "spaces-only", "invisible-only"],
)
def test_blank_description_rejected_before_any_processing(
    client: TestClient, mock_provider: MockProvider, description: str | None, error: str
) -> None:
    body = {**BASE} if description is None else {**BASE, "description": description}
    resp = client.post("/intake", json=body)
    assert resp.status_code == 422
    assert resp.json()["errors"] == [{"field": "description", "error": error}]
    assert mock_provider.calls == []
    assert client.get("/staff/queue").json() == []  # no case created


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_generated_api_docs_are_disabled(client: TestClient, path: str) -> None:
    """The strict CSP blocks the scripts these pages need, and the schema is not published (#37)."""
    assert client.get(path).status_code == 404

