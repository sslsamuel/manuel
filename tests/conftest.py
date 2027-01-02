from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import (
    app,
    get_incident_recorder,
    get_provider,
    get_recorder,
    get_staff_password,
    intake_rate_limiter,
    review_queue,
    staff_auth_failure_limiter,
    staff_rate_limiter,
)
from app.review import ReviewRecorder
from app.schemas import IntakeRequest
from tests.fakes import MockProvider


TEST_STAFF_PASSWORD = "test-only-staff-pw-0123456789"  # synthetic; never a real credential


def make_request(description: str = "The air conditioning is not blowing cold air any more.", **kw: Any) -> IntakeRequest:
    return IntakeRequest(make="Ford", model="Focus", description=description, **kw)


@pytest.fixture
def mock_provider() -> MockProvider:
    return MockProvider()


@pytest.fixture
def recorder(tmp_path) -> ReviewRecorder:  # type: ignore[no-untyped-def]
    return ReviewRecorder(tmp_path / "reviews.jsonl")


@pytest.fixture
def incident_recorder(tmp_path) -> ReviewRecorder:  # type: ignore[no-untyped-def]
    return ReviewRecorder(tmp_path / "incidents.jsonl")


@pytest.fixture
def client(
    mock_provider: MockProvider, recorder: ReviewRecorder, incident_recorder: ReviewRecorder
) -> Iterator[TestClient]:
    """API client with a mock provider (no network, no key) and temporary review/incident files."""
    app.dependency_overrides[get_provider] = lambda: mock_provider
    app.dependency_overrides[get_recorder] = lambda: recorder
    app.dependency_overrides[get_incident_recorder] = lambda: incident_recorder
    app.dependency_overrides[get_staff_password] = lambda: TEST_STAFF_PASSWORD
    with TestClient(app) as c:
        c.auth = ("staff", TEST_STAFF_PASSWORD)  # staff routes need sign-in (D-026); customer routes ignore it
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def reset_process_state() -> Iterator[None]:
    """Each test starts with empty rate-limit windows and an empty review queue (process-wide state)."""
    for state in (intake_rate_limiter, staff_rate_limiter, staff_auth_failure_limiter, review_queue):
        state.reset() if hasattr(state, "reset") else state.clear()
    yield
    for state in (intake_rate_limiter, staff_rate_limiter, staff_auth_failure_limiter, review_queue):
        state.reset() if hasattr(state, "reset") else state.clear()
