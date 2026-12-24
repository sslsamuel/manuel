from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.llm.mock import MockProvider
from app.main import app, get_provider
from app.schemas import IntakeRequest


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
