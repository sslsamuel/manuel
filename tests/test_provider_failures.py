"""AI-failure handling and usage monitoring (D-022, G4): failure types, token counts, staff view.

No network: SDK and transport errors are constructed locally and raised from a patched client.
"""

from __future__ import annotations

import json
import logging
import ssl
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from google.genai import errors

from app.audit import AUDIT_LOGGER_NAME
from app.explanations import PROVIDER_ERROR_TEXT
from app.llm.base import PromptPayload, ProviderError
from app.llm.gemini import GeminiProvider, classify_error
from app.main import app, get_provider
from app.pipeline import run_intake
from app.schemas import ProviderErrorType, ReasonCode, Route
from tests.conftest import make_request
from tests.fakes import MockProvider

FAKE_KEY = "test-key-not-real-0000"
PAYLOAD = PromptPayload(system_instruction="s", user_content="u")
BASE = {"make": "Ford", "model": "Focus"}
ROUTINE = "Air conditioning is not cold any more"


def api_error(cls: type[errors.APIError], code: int, status: str, details: str = "") -> errors.APIError:
    return cls(code, {"error": {"code": code, "status": status, "message": f"detail {details}"}})


def chained(outer: Exception, inner: Exception) -> Exception:
    """Raise outer from inner, as SDK wrappers do, and return the caught exception."""
    try:
        try:
            raise inner
        except Exception as e:
            raise outer from e
    except Exception as caught:
        return caught


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (httpx.ReadTimeout("read timed out"), ProviderErrorType.TIMEOUT),
        (httpx.ConnectTimeout("connect timed out"), ProviderErrorType.TIMEOUT),
        (TimeoutError(), ProviderErrorType.TIMEOUT),
        (httpx.ConnectError("connection refused"), ProviderErrorType.CONNECTION),
        (ssl.SSLEOFError(8, "EOF occurred in violation of protocol"), ProviderErrorType.CONNECTION),
        (chained(RuntimeError("wrapped"), httpx.ConnectError("tls")), ProviderErrorType.CONNECTION),
        (api_error(errors.ClientError, 429, "RESOURCE_EXHAUSTED"), ProviderErrorType.RATE_LIMITED),
        (api_error(errors.ClientError, 401, "UNAUTHENTICATED"), ProviderErrorType.AUTH),
        (api_error(errors.ClientError, 403, "PERMISSION_DENIED"), ProviderErrorType.AUTH),
        (api_error(errors.ClientError, 400, "INVALID_ARGUMENT", "API_KEY_INVALID"), ProviderErrorType.AUTH),
        (api_error(errors.ClientError, 404, "NOT_FOUND"), ProviderErrorType.CLIENT_ERROR),
        (api_error(errors.ClientError, 400, "INVALID_ARGUMENT"), ProviderErrorType.CLIENT_ERROR),
        (api_error(errors.ServerError, 503, "UNAVAILABLE"), ProviderErrorType.SERVER_ERROR),
        (ValueError("something else"), ProviderErrorType.OTHER),
    ],
    ids=lambda v: v.value if isinstance(v, ProviderErrorType) else type(v).__name__,
)
def test_sdk_and_transport_errors_map_to_fixed_types(exc: Exception, expected: ProviderErrorType) -> None:
    assert classify_error(exc) is expected


def _provider_raising(monkeypatch: pytest.MonkeyPatch, exc: Exception) -> GeminiProvider:
    provider = GeminiProvider(api_key=FAKE_KEY, model_id="test-model")

    def boom(**_: object) -> None:
        raise exc

    monkeypatch.setattr(provider._client.models, "generate_content", boom)
    return provider


def test_adapter_reports_type_but_never_the_message(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = f"key={FAKE_KEY} customer said 07700 900123"
    provider = _provider_raising(monkeypatch, api_error(errors.ClientError, 429, "RESOURCE_EXHAUSTED", secret))
    with pytest.raises(ProviderError) as info:
        provider.extract(PAYLOAD)
    assert info.value.error_type is ProviderErrorType.RATE_LIMITED
    assert str(info.value) == "provider call failed (ClientError)"
    assert FAKE_KEY not in str(info.value) and "07700" not in str(info.value)


def _provider_returning(monkeypatch: pytest.MonkeyPatch, response: Any) -> GeminiProvider:
    provider = GeminiProvider(api_key=FAKE_KEY, model_id="test-model")
    monkeypatch.setattr(provider._client.models, "generate_content", lambda **_: response)
    return provider


def usage(prompt: int | None, candidates: int | None, thoughts: int | None = None) -> SimpleNamespace:
    return SimpleNamespace(prompt_token_count=prompt, candidates_token_count=candidates, thoughts_token_count=thoughts)


@pytest.mark.parametrize(
    ("metadata", "expected"),
    [
        (usage(512, 80), (512, 80)),
        (usage(512, 80, 30), (512, 110)),  # thinking tokens count as output
        (usage(None, None), (None, None)),
        (None, (None, None)),
    ],
    ids=["plain", "with-thinking", "counts-missing", "no-metadata"],
)
def test_adapter_returns_token_counts(monkeypatch: pytest.MonkeyPatch, metadata: Any, expected: tuple) -> None:
    provider = _provider_returning(monkeypatch, SimpleNamespace(text='{"a": 1}', usage_metadata=metadata))
    response = provider.extract(PAYLOAD)
    assert response.text == '{"a": 1}'
    assert (response.input_tokens, response.output_tokens) == expected


class _Blocked:
    usage_metadata = None

    @property
    def text(self) -> str:
        raise ValueError("response was blocked")


@pytest.mark.parametrize("response", [SimpleNamespace(text="", usage_metadata=None), _Blocked()], ids=["empty", "blocked"])
def test_empty_or_blocked_response(monkeypatch: pytest.MonkeyPatch, response: Any) -> None:
    with pytest.raises(ProviderError) as info:
        _provider_returning(monkeypatch, response).extract(PAYLOAD)
    assert info.value.error_type is ProviderErrorType.EMPTY_OR_BLOCKED


# --- Pipeline, logs and staff view --------------------------------------------------------


def test_failure_type_recorded_on_sheet() -> None:
    sheet = run_intake(make_request(), MockProvider(ProviderError("x", ProviderErrorType.TIMEOUT))).sheet
    assert sheet.route is Route.MORE_INFORMATION_NEEDED
    assert sheet.reason_codes == [ReasonCode.PROVIDER_ERROR]
    assert sheet.provider_error_type is ProviderErrorType.TIMEOUT


def test_no_failure_type_when_the_call_worked() -> None:
    assert run_intake(make_request(), MockProvider()).sheet.provider_error_type is None


def audit_events(caplog: pytest.LogCaptureFixture, event: str) -> list[dict[str, Any]]:
    found = [json.loads(r.getMessage()) for r in caplog.records if r.name == AUDIT_LOGGER_NAME]
    return [e for e in found if e["event"] == event]


def test_failure_type_logged_without_message(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    app.dependency_overrides[get_provider] = lambda: MockProvider(
        ProviderError(f"upstream said {FAKE_KEY} Jane Smith", ProviderErrorType.CONNECTION)
    )
    assert client.post("/intake", json={**BASE, "description": ROUTINE}).status_code == 201
    event = audit_events(caplog, "intake")[-1]
    assert event["provider_error_type"] == "CONNECTION"
    assert (event["input_tokens"], event["output_tokens"]) == (None, None)
    everything = caplog.text + "\n".join(r.getMessage() for r in caplog.records)
    assert FAKE_KEY not in everything and "Jane Smith" not in everything and "upstream said" not in everything


def test_token_counts_logged_for_intake_and_follow_up(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    vague = MockProvider(
        {"systems": [], "symptoms": ["noise"], "warning_indicators": [], "missing_information_questions": ["Where?"],
         "staff_summary": "Vague noise.", "is_ambiguous": True, "is_contradictory": False, "is_unsupported": False,
         "possible_safety_concern": False},
        input_tokens=600, output_tokens=90,
    )
    app.dependency_overrides[get_provider] = lambda: vague
    ref = client.post("/intake", json={**BASE, "description": "A funny noise sometimes"}).json()["reference"]
    client.post(f"/intake/{ref}/follow-up", json={"answers": ["Front left"]})
    intake, follow_up = audit_events(caplog, "intake")[-1], audit_events(caplog, "follow_up")[-1]
    assert (intake["input_tokens"], intake["output_tokens"], intake["provider_error_type"]) == (600, 90, None)
    assert (follow_up["input_tokens"], follow_up["output_tokens"]) == (600, 90)


def test_no_token_counts_when_ai_not_called(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    app.dependency_overrides[get_provider] = lambda: MockProvider(input_tokens=600, output_tokens=90)
    client.post("/intake", json={**BASE, "description": "Smoke coming from under the bonnet"})
    event = audit_events(caplog, "intake")[-1]
    assert (event["ai_used"], event["input_tokens"], event["output_tokens"]) == (False, None, None)


@pytest.mark.parametrize(
    ("provider", "unavailable"),
    [
        (MockProvider(ProviderError("x", ProviderErrorType.TIMEOUT)), True),
        (None, True),  # not configured
        (MockProvider(), False),
    ],
    ids=["provider-error", "not-configured", "working"],
)
def test_staff_queue_marks_ai_unavailable(client: TestClient, provider: MockProvider | None, unavailable: bool) -> None:
    app.dependency_overrides[get_provider] = lambda: provider
    ref = client.post("/intake", json={**BASE, "description": ROUTINE}).json()["reference"]
    item = next(i for i in client.get("/staff/queue").json() if i["reference"] == ref)
    assert item["ai_unavailable"] is unavailable


def test_staff_case_view_carries_failure_type(client: TestClient) -> None:
    app.dependency_overrides[get_provider] = lambda: MockProvider(ProviderError("x", ProviderErrorType.RATE_LIMITED))
    ref = client.post("/intake", json={**BASE, "description": ROUTINE}).json()["reference"]
    assert client.get(f"/staff/cases/{ref}").json()["sheet"]["provider_error_type"] == "RATE_LIMITED"


def test_every_failure_type_has_staff_text(client: TestClient) -> None:
    texts = client.get("/options").json()["provider_error_text"]
    assert set(texts) == {t.value for t in ProviderErrorType}
    assert set(PROVIDER_ERROR_TEXT) == set(ProviderErrorType)
