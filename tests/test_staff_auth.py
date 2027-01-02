"""Staff access control (D-026): HTTP Basic on every staff route, fail closed, failed-attempt limit."""

from __future__ import annotations

import base64
import json
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.audit import AUDIT_LOGGER_NAME, AUTH_FIELDS
from app.config import MIN_STAFF_PASSWORD_CHARS, Settings, staff_password_problem
from app.main import STAFF_AUTH_FAILURES_ALLOWED, app, get_staff_password
from app.ratelimit import SlidingWindowRateLimiter
from tests.conftest import TEST_STAFF_PASSWORD

BASE = {"make": "Ford", "model": "Focus"}
UNKNOWN_REF = "00000000-0000-0000-0000-000000000000"
STAFF_ROUTES = [
    ("GET", "/staff", None),
    ("GET", "/staff/queue", None),
    ("GET", f"/staff/cases/{UNKNOWN_REF}", None),
    ("POST", f"/staff/cases/{UNKNOWN_REF}/review", {"decision": "APPROVED"}),
]


def call(client: TestClient, method: str, path: str, body: Any, auth: Any) -> Any:
    return client.request(method, path, json=body, auth=auth)


def audit_events(caplog: pytest.LogCaptureFixture, event: str) -> list[dict[str, Any]]:
    found = [json.loads(r.getMessage()) for r in caplog.records if r.name == AUDIT_LOGGER_NAME]
    return [e for e in found if e["event"] == event]


@pytest.mark.parametrize(("method", "path", "body"), STAFF_ROUTES, ids=[r[1].split("/")[-1] or "page" for r in STAFF_ROUTES])
def test_every_staff_route_needs_sign_in(client: TestClient, method: str, path: str, body: Any) -> None:
    client.auth = None
    resp = call(client, method, path, body, auth=None)
    assert resp.status_code == 401
    assert resp.headers["WWW-Authenticate"] == 'Basic realm="Manuel AI staff"'  # the browser shows its sign-in box
    assert resp.json() == {"detail": "Staff sign-in required."}


@pytest.mark.parametrize(("method", "path", "body"), STAFF_ROUTES, ids=[r[1].split("/")[-1] or "page" for r in STAFF_ROUTES])
def test_correct_password_passes(client: TestClient, method: str, path: str, body: Any) -> None:
    resp = call(client, method, path, body, auth=("staff", TEST_STAFF_PASSWORD))
    assert resp.status_code in (200, 404)  # 404: the unknown case reference, i.e. past the sign-in check


@pytest.mark.parametrize(
    "auth",
    [("staff", "wrong-password-0123456789"), ("admin", TEST_STAFF_PASSWORD), ("staff", TEST_STAFF_PASSWORD[:-1])],
    ids=["wrong-password", "wrong-username", "almost-right"],
)
def test_wrong_credentials_refused(client: TestClient, auth: tuple[str, str]) -> None:
    assert client.get("/staff/queue", auth=auth).status_code == 401


def test_customer_routes_need_no_sign_in(client: TestClient) -> None:
    client.auth = None
    assert client.get("/").status_code == 200
    assert client.get("/options").status_code == 200
    assert client.post("/intake", json={**BASE, "description": "Air conditioning is not cold any more"}).status_code == 201


def test_failed_sign_in_logged_without_credentials(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    guess = "attacker-guess-9876543210"
    client.get("/staff/queue", auth=("someone", guess))
    client.auth = None
    client.get("/staff/queue")
    events = audit_events(caplog, "auth_failed")
    assert [e["reason"] for e in events] == ["WRONG", "MISSING"]
    assert all(set(e) == AUTH_FIELDS and e["path"] == "/staff/queue" for e in events)
    header = base64.b64encode(f"someone:{guess}".encode()).decode()
    everything = caplog.text + "\n".join(r.getMessage() for r in caplog.records)
    for secret in (guess, "someone", header, TEST_STAFF_PASSWORD, "testclient"):
        assert secret not in everything


def test_repeated_failures_lock_out_even_the_right_password(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    for _ in range(STAFF_AUTH_FAILURES_ALLOWED):
        assert client.get("/staff/queue", auth=("staff", "guess-guess-guess-guess")).status_code == 401
    resp = client.get("/staff/queue", auth=("staff", TEST_STAFF_PASSWORD))
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
    assert audit_events(caplog, "auth_failed")[-1]["reason"] == "LOCKED_OUT"


def test_successful_sign_ins_do_not_count_towards_lockout(client: TestClient) -> None:
    for _ in range(STAFF_AUTH_FAILURES_ALLOWED + 5):
        assert client.get("/staff/queue").status_code == 200


def test_staff_routes_fail_closed_without_a_usable_password(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    """get_staff_password returns None when the password is missing, too short or a placeholder."""
    caplog.set_level(logging.INFO)
    app.dependency_overrides[get_staff_password] = lambda: None
    for auth in (("staff", TEST_STAFF_PASSWORD), ("staff", ""), None):
        resp = client.get("/staff/queue", auth=auth)
        assert resp.status_code == 503
        assert "not configured" in resp.json()["detail"]
    assert audit_events(caplog, "auth_failed")[-1]["reason"] == "NOT_CONFIGURED"
    client.auth = None
    assert client.post("/intake", json={**BASE, "description": "Air conditioning is not cold any more"}).status_code == 201


@pytest.mark.parametrize(
    ("password", "problem"),
    [
        ("", "missing"),
        ("short-pw-123", "too_short"),
        ("change-me-to-a-long-random-value", "placeholder"),
        ("your-staff-password-goes-here", "placeholder"),
        ("EXAMPLE-0123456789abcdef", "placeholder"),
        ("x" * (MIN_STAFF_PASSWORD_CHARS - 1), "too_short"),
        ("k3Jq9ZtR2vLm8WbN5cYd0aFh", None),  # shape of secrets.token_urlsafe(18+)
    ],
)
def test_password_rules(password: str, problem: str | None) -> None:
    assert staff_password_problem(password) == problem


def test_password_is_read_from_the_environment_and_never_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MANUEL_STAFF_PASSWORD", "  k3Jq9ZtR2vLm8WbN5cYd0aFh  ")
    settings = Settings.from_env()
    assert settings.staff_password == "k3Jq9ZtR2vLm8WbN5cYd0aFh"
    assert "k3Jq9ZtR2vLm8WbN5cYd0aFh" not in repr(settings)


def test_peek_does_not_record() -> None:
    now = [0.0]
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=10, clock=lambda: now[0])
    assert limiter.peek("a") is None
    limiter.check("a")
    assert limiter.peek("a") is None and limiter.peek("a") is None  # peeking twice does not fill the window
    limiter.check("a")
    assert limiter.peek("a") == pytest.approx(10.0)
    now[0] = 10.5
    assert limiter.peek("a") is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),  # not set at all
        ("short-pw-123", None),
        ("change-me-to-a-long-random-value", None),  # the kind of placeholder .env.example holds
        ("k3Jq9ZtR2vLm8WbN5cYd0aFh", "k3Jq9ZtR2vLm8WbN5cYd0aFh"),
    ],
    ids=["missing", "too-short", "placeholder", "good"],
)
def test_real_password_loader_fails_closed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any, value: str | None, expected: str | None
) -> None:
    """The unmocked loader: an unusable password gives None (staff routes answer 503), never "" or the weak value."""
    monkeypatch.chdir(tmp_path)  # empty folder: the developer's real .env is never read
    if value is None:
        monkeypatch.delenv("MANUEL_STAFF_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("MANUEL_STAFF_PASSWORD", value)
    get_staff_password.cache_clear()
    try:
        assert get_staff_password() == expected
    finally:
        get_staff_password.cache_clear()

