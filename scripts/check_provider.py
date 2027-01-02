"""Check that this machine can reach the AI provider (D-022). Makes exactly one model call.

Sends one short synthetic description through the same adapter and prompt the app uses,
then prints whether it worked, how long it took, the failure type if it failed, and the
token counts. Never prints the API key, the provider's error message or the response text.

    uv run python scripts/check_provider.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings, load_dotenv  # noqa: E402
from app.explanations import PROVIDER_ERROR_TEXT  # noqa: E402
from app.extraction import ExtractionInvalid, ExtractionPolicyViolation, parse_extraction  # noqa: E402
from app.llm.base import ProviderError  # noqa: E402
from app.llm.gemini import GeminiProvider  # noqa: E402
from app.llm.prompt import PROMPT_VERSION, build_prompt  # noqa: E402
from app.schemas import IntakeRequest  # noqa: E402

SYNTHETIC = IntakeRequest(make="Ford", model="Focus", description="The air conditioning blows warm air on the coldest setting.")


def main() -> int:
    load_dotenv()
    settings = Settings.from_env()
    if not settings.gemini_api_key:
        print("NOT CONFIGURED: GEMINI_API_KEY is not set (no call made). See README, step 3.")
        return 1
    provider = GeminiProvider(api_key=settings.gemini_api_key, model_id=settings.gemini_model)
    print(f"Model: {settings.gemini_model} | prompt: {PROMPT_VERSION} | timeout {provider.timeout_ms // 1000}s "
          f"x {provider.max_attempts} attempts")
    started = time.perf_counter()
    try:
        response = provider.extract(build_prompt(SYNTHETIC, SYNTHETIC.description))
    except ProviderError as exc:
        seconds = time.perf_counter() - started
        print(f"FAILED after {seconds:.1f}s: {exc.error_type.value} ({PROVIDER_ERROR_TEXT[exc.error_type]})")
        return 2
    seconds = time.perf_counter() - started
    try:
        parse_extraction(response.text)
        valid = "valid"
    except (ExtractionInvalid, ExtractionPolicyViolation):
        valid = "INVALID (the app would discard it)"
    print(f"OK in {seconds:.1f}s | response {valid} | tokens in={response.input_tokens} out={response.output_tokens}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
