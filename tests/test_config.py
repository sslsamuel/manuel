"""Provider selection and settings (D-012, NFR-03). Never reads the developer's .env."""

from __future__ import annotations

import pytest

from app.config import DEFAULT_GEMINI_MODEL, Settings
from app.llm.gemini import GeminiProvider
from app.main import build_provider

FAKE_KEY = "test-key-not-real-0000000000"


def test_no_key_means_no_provider() -> None:
    assert build_provider(Settings(gemini_api_key="")) is None


def test_key_builds_gemini_provider_without_network() -> None:
    provider = build_provider(Settings(gemini_api_key=FAKE_KEY))
    assert isinstance(provider, GeminiProvider)
    assert provider.model_id == DEFAULT_GEMINI_MODEL


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", f"  {FAKE_KEY}  ")
    monkeypatch.setenv("GEMINI_MODEL", "some-other-model")
    settings = Settings.from_env()
    assert settings.gemini_api_key == FAKE_KEY
    assert settings.gemini_model == "some-other-model"


def test_model_defaults_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert Settings.from_env().gemini_model == DEFAULT_GEMINI_MODEL


def test_key_never_appears_in_settings_repr() -> None:
    assert FAKE_KEY not in repr(Settings(gemini_api_key=FAKE_KEY))


def test_app_package_does_not_import_test_code() -> None:
    """Test doubles must not ship with the app (D-012)."""
    from pathlib import Path

    app_dir = Path(__file__).resolve().parents[1] / "app"
    offenders = [p.name for p in app_dir.rglob("*.py") if "tests." in p.read_text() or "MockProvider" in p.read_text()]
    assert offenders == []
