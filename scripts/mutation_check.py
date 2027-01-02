"""Mutation check: disable each key control and confirm the test suite fails.

A passing test suite only proves something if the tests would FAIL when a
control is removed. This script applies one small sabotage at a time, runs
pytest, records whether the suite caught it, and always restores the file.

    uv run python scripts/mutation_check.py

History: first run on 2026-12-24 (all caught). That run also revealed that
same-length edits within one second can leave stale bytecode, so bytecode
writing is disabled here.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (control description, file, original text, sabotaged text)
MUTATIONS: list[tuple[str, str, str, str]] = [
    (
        "Safety screen runs before AI (FR-03)",
        "app/pipeline.py",
        "if safety.is_red_flag:",
        "if False:",
    ),
    (
        "PII redaction before provider call (FR-04)",
        "app/pipeline.py",
        "redaction = redact(request.description)",
        "redaction = type('R', (), {'text': request.description, 'redacted_types': ()})()",
    ),
    (
        "Model output rejects unexpected fields (FR-06)",
        "app/schemas.py",
        'model_config = ConfigDict(extra="forbid")\n\n    systems',
        'model_config = ConfigDict(extra="ignore")\n\n    systems',
    ),
    (
        "Validation errors never echo input (NFR-05)",
        "app/main.py",
        '"error": e["type"]}',
        '"error": e["type"], "input": str(e.get("input"))}',
    ),
    (
        "Disallowed model statements rejected (FR-06)",
        "app/extraction.py",
        "if any(_POLICY_VIOLATION.search(t) for t in free_text):",
        "if False:",
    ),
    (
        "Audit log never records the description (NFR-01)",
        "app/main.py",
        "    return IntakeAcknowledgement(reference=outcome.sheet.request_id, follow_up_questions=outcome.follow_up_questions)",
        "    import logging; logging.getLogger('manuel.audit').info(request.description)\n"
        "    return IntakeAcknowledgement(reference=outcome.sheet.request_id, follow_up_questions=outcome.follow_up_questions)",
    ),
    (
        "Attacker-controlled field names not logged (NFR-01)",
        "app/main.py",
        'return name if name.split(".")[0] in _KNOWN_FIELDS else "<unexpected_field>"',
        "return name",
    ),
    (
        "Request body size limit (NFR-04)",
        "app/main.py",
        "max_body_size=MAX_BODY_BYTES,",
        "max_body_size=None,",
    ),
    (
        "Per-client rate limit (NFR-04)",
        "app/main.py",
        "    if wait is not None:",
        "    if False:",
    ),
    (
        "Unexpected errors return a generic message (NFR-05)",
        "app/main.py",
        'content={"detail": "Internal error", "error_id": error_id}',
        'content={"detail": str(exc), "error_id": error_id}',
    ),
    (
        "Provider errors never carry SDK messages/secrets (NFR-03)",
        "app/llm/gemini.py",
        'raise ProviderError(f"provider call failed ({type(exc).__name__})", classify_error(exc)) from None',
        "raise ProviderError(str(exc), classify_error(exc))",
    ),
    (
        "Unicode normalisation before safety screen (D-017)",
        "app/schemas.py",
        "BeforeValidator(lambda v: normalise_text(v) if isinstance(v, str) else v),",
        "BeforeValidator(lambda v: v),",
    ),
    (
        "Model safety flag escalates (D-008)",
        "app/pipeline.py",
        "if extraction.possible_safety_concern:",
        "if False:",
    ),
    (
        "Case text deleted once a decision is recorded (D-019)",
        "app/review.py",
        "case = self._cases.pop(reference, None)",
        "case = self._cases.get(reference)",
    ),
    (
        "Only one decision per case (D-019)",
        "app/review.py",
        "            self._reviewed[reference] = None\n",
        "",
    ),
    (
        "Pending cases expire after 24 hours (D-019)",
        "app/review.py",
        "if oldest.received_at > cutoff:",
        "if True:",
    ),
    (
        "Rejection requires a reason (FR-10)",
        "app/review.py",
        "(self.rejection_reason is None or any(",
        "(any(",
    ),
    (
        "CSP forbids inline scripts (D-019)",
        "app/main.py",
        "script-src 'self';",
        "script-src 'self' 'unsafe-inline';",
    ),
    (
        "Everyday 'not working' wordings escalate (D-021)",
        "app/safety.py",
        "_NOT_WORKING = (",
        "_NOT_WORKING = \"(?!x)x\" if True else (",
    ),
    (
        "Attacker-chosen URL paths not logged (D-019)",
        "app/main.py",
        'return path if path in known else "<other_path>"',
        "return path",
    ),
    (
        "Safety screen runs on follow-up answers (D-023)",
        "app/pipeline.py",
        'answer_safety = screen_text("\\n".join(a for a in answers if a))',
        'answer_safety = screen_text("")',
    ),
    (
        "Questions asking for personal details never shown to the customer (D-023)",
        "app/pipeline.py",
        "if not _PERSONAL_DETAIL_REQUEST.search(q)]",
        "if True]",
    ),
    (
        "Only one round of follow-up answers per case (D-023)",
        "app/review.py",
        "if not case.follow_up_questions or case.follow_up_used:",
        "if not case.follow_up_questions:",
    ),
    (
        "Staff see what the first step sent to the AI when answers go urgent (D-023, D-022)",
        "app/main.py",
        "text_sent_to_ai = outcome.text_sent_to_ai if outcome.text_sent_to_ai is not None else case.text_sent_to_ai",
        "text_sent_to_ai = outcome.text_sent_to_ai",
    ),
    (
        "Staff escalation to urgent is recorded as a safety incident (D-024)",
        "app/review.py",
        "safety_escalation=final_route is Route.URGENT_MANUAL_REVIEW and sheet.route is not Route.URGENT_MANUAL_REVIEW,",
        "safety_escalation=False,",
    ),
    (
        "Staff routes require the staff password (D-026)",
        "app/main.py",
        "    if not ok:\n        staff_auth_failure_limiter.check(client_key)",
        "    if False:\n        staff_auth_failure_limiter.check(client_key)",
    ),
    (
        "Repeated failed sign-ins lock the client out (D-026)",
        "app/main.py",
        "wait = staff_auth_failure_limiter.peek(client_key)",
        "wait = None",
    ),
    (
        "Staff routes fail closed without a usable password (D-026)",
        "app/main.py",
        "return password if staff_password_problem(password) is None else None",
        "return password or \"\"",
    ),
    (
        "Generated API docs pages disabled (#37)",
        "app/main.py",
        "    docs_url=None,\n    redoc_url=None,\n    openapi_url=None,\n",
        "",
    ),
]


def _clear_bytecode() -> None:
    for cache in ROOT.rglob("__pycache__"):
        if ".venv" not in cache.parts:
            shutil.rmtree(cache, ignore_errors=True)


def run_tests() -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"],
        cwd=ROOT, capture_output=True, text=True, env=env,
    )


def main() -> int:
    caught = 0
    for description, rel_path, original, sabotage in MUTATIONS:
        path = ROOT / rel_path
        source = path.read_text()
        if original not in source:
            print(f"SKIPPED  {description}: pattern not found in {rel_path} (update this script)")
            continue
        try:
            path.write_text(source.replace(original, sabotage, 1))
            _clear_bytecode()
            result = run_tests()
        finally:
            path.write_text(source)
            _clear_bytecode()
        summary = (result.stdout.strip().splitlines() or ["(no output)"])[-1]
        if result.returncode != 0:
            caught += 1
            print(f"CAUGHT   {description}: {summary}")
        else:
            print(f"MISSED   {description}: {summary}")
    print(f"\n{caught}/{len(MUTATIONS)} mutations caught by the test suite")
    final = run_tests()
    print("Clean suite after restore:", (final.stdout.strip().splitlines() or ["?"])[-1])
    return 0 if caught == len(MUTATIONS) and final.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
