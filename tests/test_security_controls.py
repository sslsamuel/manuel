"""NFR-03, NFR-04, NFR-05: abuse limits, secret non-disclosure and sanitised errors."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.audit import AUDIT_LOGGER_NAME
from app.llm.base import PromptPayload, ProviderError
from app.llm.gemini import GeminiProvider
from app.main import INTAKE_REQUESTS_PER_MINUTE, MAX_BODY_BYTES, app, get_provider
from app.ratelimit import SlidingWindowRateLimiter

FAKE_KEY = "AIzaFAKE-test-key-0000000000000000000000"  # shaped like a Google key, not real
VALID = {"make": "Ford", "model": "Focus", "description": "The air conditioning is not blowing cold air."}
ROOT = Path(__file__).resolve().parents[1]


def _audit_events(caplog: pytest.LogCaptureFixture) -> list[dict]:
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == AUDIT_LOGGER_NAME]


# --- Request size limit (NFR-04) -------------------------------------------------


def test_oversized_body_rejected_with_413(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    padding = "x" * (MAX_BODY_BYTES + 1)
    resp = client.post("/intake", content=json.dumps({**VALID, "description": padding}), headers={"Content-Type": "application/json"})
    assert resp.status_code == 413
    assert "xxxx" not in resp.text
    event = _audit_events(caplog)[-1]
    assert event["event"] == "request_rejected" and event["status"] == 413


def test_oversized_chunked_body_without_content_length_rejected(client: TestClient) -> None:
    """A client cannot bypass the limit by omitting Content-Length (streamed body)."""

    def chunks():
        yield b'{"make":"Ford","model":"Focus","description":"'
        for _ in range(20):
            yield b"y" * 1024
        yield b'"}'

    resp = client.post("/intake", content=chunks(), headers={"Content-Type": "application/json"})
    assert resp.status_code == 413


def test_normal_request_within_body_limit(client: TestClient) -> None:
    assert client.post("/intake", json={**VALID, "description": "é" * 1000}).status_code == 200


# --- Rate limiting (NFR-04) --------------------------------------------------------


def test_rate_limit_returns_429_with_retry_after(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    for _ in range(INTAKE_REQUESTS_PER_MINUTE):
        assert client.post("/intake", json=VALID).status_code == 200
    resp = client.post("/intake", json=VALID)
    assert resp.status_code == 429
    assert int(resp.headers["Retry-After"]) >= 1
    event = _audit_events(caplog)[-1]
    assert event["status"] == 429
    assert "testclient" not in caplog.text  # client address is never logged


def test_rate_limited_request_never_reaches_model(client: TestClient, mock_provider) -> None:  # type: ignore[no-untyped-def]
    for _ in range(INTAKE_REQUESTS_PER_MINUTE + 3):
        client.post("/intake", json=VALID)
    assert len(mock_provider.calls) == INTAKE_REQUESTS_PER_MINUTE  # protects the model quota


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_sliding_window_frees_slots_after_window() -> None:
    clock = FakeClock()
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=60, clock=clock)
    assert limiter.check("a") is None and limiter.check("a") is None
    assert limiter.check("a") == pytest.approx(60)
    clock.now += 30
    assert limiter.check("a") == pytest.approx(30)
    clock.now += 30.1
    assert limiter.check("a") is None


def test_clients_are_limited_independently() -> None:
    limiter = SlidingWindowRateLimiter(limit=1, clock=FakeClock())
    assert limiter.check("a") is None
    assert limiter.check("b") is None
    assert limiter.check("a") is not None


def test_tracked_clients_memory_is_bounded() -> None:
    clock = FakeClock()
    limiter = SlidingWindowRateLimiter(limit=5, window_seconds=60, clock=clock, max_tracked_clients=100)
    for i in range(100):
        limiter.check(f"old-{i}")
    clock.now += 61
    limiter.check("new")
    assert limiter.tracked_clients <= 2


# --- Sanitised errors and secret non-disclosure (NFR-03, NFR-05) ---------------------


class ExplodingProvider:
    """Simulates an unexpected bug whose exception message contains the API key."""

    model_id = "exploding"

    def extract(self, payload: PromptPayload) -> str:
        raise RuntimeError(f"unexpected failure with key={FAKE_KEY} for text {payload.user_content[:30]}")


def test_unexpected_error_returns_generic_500_without_secrets(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    app.dependency_overrides[get_provider] = lambda: ExplodingProvider()
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            resp = c.post("/intake", json=VALID)
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 500
    body = resp.json()
    assert body["detail"] == "Internal error" and "error_id" in body
    for leaked in (FAKE_KEY, "Traceback", "RuntimeError", "air conditioning"):
        assert leaked not in resp.text
    event = _audit_events(caplog)[-1]
    assert event["event"] == "internal_error" and event["error_type"] == "RuntimeError"
    assert event["error_id"] == body["error_id"]  # lets staff correlate a report with the log
    assert FAKE_KEY not in caplog.text and "air conditioning" not in caplog.text


def test_gemini_adapter_hides_sdk_error_details(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = GeminiProvider(api_key=FAKE_KEY, model_id="test-model")

    def boom(**_: object) -> None:
        raise ValueError(f"401 API key {FAKE_KEY} invalid")

    monkeypatch.setattr(provider._client.models, "generate_content", boom)
    with pytest.raises(ProviderError) as info:
        provider.extract(PromptPayload(system_instruction="s", user_content="u"))
    assert FAKE_KEY not in str(info.value)
    assert str(info.value) == "provider call failed (ValueError)"
    assert info.value.__suppress_context__  # original exception not chained into tracebacks


def test_gemini_adapter_has_bounded_timeout_and_retries() -> None:
    provider = GeminiProvider(api_key=FAKE_KEY, model_id="test-model")
    assert provider.timeout_ms == 20_000
    assert provider.max_attempts == 2
    assert provider.max_output_tokens == 2048


@pytest.mark.parametrize("path", ["/.env", "/.env.example", "/app/config.py", "/../.env"])
def test_no_files_served(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


def test_unknown_route_logged_and_generic(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    resp = client.get("/admin")
    assert resp.status_code == 404 and resp.json() == {"detail": "Not Found"}
    assert _audit_events(caplog)[-1]["status"] == 404


# Secret scanning strategy (D-015): GitHub secret scanning with push protection is
# the primary control (maintained detection for many providers' key formats).
# This test is a provider-agnostic local backstop: instead of guessing key
# formats, it checks that no repository file contains the ACTUAL secret values
# in use, whatever provider issued them.
_SECRET_ENV_NAME = re.compile(r"(API_KEY|SECRET|TOKEN)$")
_SKIP_DIRS = {".git", ".venv", "private", "__pycache__", ".pytest_cache"}


def _repo_text_files() -> list[tuple[str, str]]:
    """Text files that could be committed. Never opens .env (it holds the real key)."""
    files = []
    for path in ROOT.rglob("*"):
        rel = path.relative_to(ROOT)
        if path.is_dir() or _SKIP_DIRS.intersection(rel.parts) or path.name == ".env":
            continue
        try:
            files.append((str(rel), path.read_text(encoding="utf-8")))
        except (UnicodeDecodeError, OSError):
            continue
    return files


def test_repository_does_not_contain_real_secrets() -> None:
    """Exact-value scan for every secret in the environment, any provider or format.

    Uses environment variables whose names end in API_KEY, SECRET or TOKEN; reads
    them from the environment only, never from .env. Skipped when none are set
    (e.g. CI, which needs no secrets). To run locally with your key loaded:
        set -a; source .env; set +a; uv run pytest -k real_secrets
    The failure message lists variable and file names only, never values.
    """
    secrets = {name: value.strip() for name, value in os.environ.items() if _SECRET_ENV_NAME.search(name) and len(value.strip()) >= 16}
    if not secrets:
        pytest.skip("no API_KEY/SECRET/TOKEN environment variables set")
    files = _repo_text_files()
    offenders = sorted({f"{name} in {file}" for name, value in secrets.items() for file, text in files if value in text})
    assert offenders == [], f"real secret values found: {offenders}"
