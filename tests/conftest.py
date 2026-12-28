from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_provider, get_recorder, intake_rate_limiter, review_queue, staff_rate_limiter
from app.review import ReviewRecorder
from app.schemas import IntakeRequest
from tests.fakes import MockProvider


def make_request(description: str = "The air conditioning is not blowing cold air any more.", **kw: Any) -> IntakeRequest:
    return IntakeRequest(make="Ford", model="Focus", description=description, **kw)


@pytest.fixture
def mock_provider() -> MockProvider:
    return MockProvider()


@pytest.fixture
def recorder(tmp_path) -> ReviewRecorder:  # type: ignore[no-untyped-def]
    return ReviewRecorder(tmp_path / "reviews.jsonl")


@pytest.fixture
def client(mock_provider: MockProvider, recorder: ReviewRecorder) -> Iterator[TestClient]:
    """API client with a mock provider (no network, no key) and a temporary review file."""
    app.dependency_overrides[get_provider] = lambda: mock_provider
    app.dependency_overrides[get_recorder] = lambda: recorder
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def reset_process_state() -> Iterator[None]:
    """Each test starts with empty rate-limit windows and an empty review queue (process-wide state)."""
    for state in (intake_rate_limiter, staff_rate_limiter, review_queue):
        state.reset() if hasattr(state, "reset") else state.clear()
    yield
    for state in (intake_rate_limiter, staff_rate_limiter, review_queue):
        state.reset() if hasattr(state, "reset") else state.clear()
