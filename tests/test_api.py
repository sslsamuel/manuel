"""End-to-end API tests with the provider mocked (FR-09, NFR-05)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.llm.mock import MockProvider

BASE = {"make": "Ford", "model": "Focus", "year": 2017, "mileage": 82000}


def test_routine_end_to_end(client: TestClient) -> None:
    resp = client.post("/intake", json={**BASE, "description": "Air conditioning is not cold any more"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["route"] == "ROUTINE_DIAGNOSTIC"
    assert body["human_approval_required"] is True
    assert body["limitations"]
    assert body["reason_codes"] == ["SUPPORTED_SYSTEM_IDENTIFIED"]


def test_urgent_end_to_end_bypasses_model(client: TestClient, mock_provider: MockProvider) -> None:
    resp = client.post("/intake", json={**BASE, "description": "Brake pedal feels spongy"})
    assert resp.json()["route"] == "URGENT_MANUAL_REVIEW"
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


def test_every_valid_response_requires_human_approval(client: TestClient) -> None:
    descriptions = ["Air conditioning not cold", "Brake pedal feels spongy", "It makes a funny noise sometimes"]
    for d in descriptions:
        assert client.post("/intake", json={**BASE, "description": d + " lately."}).json()["human_approval_required"] is True
