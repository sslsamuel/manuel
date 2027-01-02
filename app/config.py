"""Configuration from environment variables (NFR-03). Secrets are never hard-coded."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

# Staff password (D-026): long enough to resist guessing under the failed-attempt limit, and not
# a value copied from documentation. Generate one with:
#   uv run python -c "import secrets; print(secrets.token_urlsafe(24))"
MIN_STAFF_PASSWORD_CHARS = 16
_PLACEHOLDER_HINTS = ("change", "placeholder", "example", "your", "password", "secret", "xxxx")


def load_dotenv(path: Path = Path(".env")) -> None:
    """Minimal .env loader: KEY=VALUE lines; existing environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    gemini_model: str = DEFAULT_GEMINI_MODEL
    gemini_api_key: str = field(default="", repr=False)  # repr=False: never printed
    staff_password: str = field(default="", repr=False)

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            gemini_model=os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip(),
            gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
            staff_password=os.environ.get("MANUEL_STAFF_PASSWORD", "").strip(),
        )


def staff_password_problem(password: str) -> str | None:
    """Why a staff password must not be used ("missing", "too_short", "placeholder"), or None if acceptable."""
    if not password:
        return "missing"
    if len(password) < MIN_STAFF_PASSWORD_CHARS:
        return "too_short"
    if any(hint in password.lower() for hint in _PLACEHOLDER_HINTS):
        return "placeholder"
    return None
