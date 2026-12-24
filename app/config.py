"""Configuration from environment variables (NFR-03). Secrets are never hard-coded."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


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
    provider: str = "gemini"
    gemini_model: str = DEFAULT_GEMINI_MODEL
    gemini_api_key: str = field(default="", repr=False)  # repr=False: never printed

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            provider=os.environ.get("MANUEL_LLM_PROVIDER", "gemini").strip().lower(),
            gemini_model=os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip(),
            gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        )
