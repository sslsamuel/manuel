from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_provider, intake_rate_limiter
from app.schemas import IntakeRequest
from tests.fakes import MockProvider


def make_request(description: str = "The air conditioning is not blowing cold air any more.", **kw: Any) -> IntakeRequest:
    return IntakeRequest(make="Ford", model="Focus", description=description, **kw)


@pytest.fixture
def mock_provider() -> MockProvider:
    return MockProvider()


@pytest.fixture
def client(mock_provider: MockProvider) -> Iterator[TestClient]:
    """API client with the provider overridden by a mock: no network, no key needed."""
    app.dependency_overrides[get_provider] = lambda: mock_provider
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def reset_rate_limiter() -> Iterator[None]:
    """Each test starts with an empty rate-limit window (the limiter is process-wide)."""
    intake_rate_limiter.reset()
    yield
    intake_rate_limiter.reset()
