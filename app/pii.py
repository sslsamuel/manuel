"""Redaction of obvious PII from free text before any external model call (FR-04).

Pattern-based detection is a minimisation control with known limits: it will
miss names given without a cue phrase, addresses without a postcode, and
unusual formats. It is one layer alongside the no-identity-fields schema and
metadata-only logging, not a guarantee.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Order matters: more specific patterns run first.
PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(\.[\w-]+)+\b")),
    ("VIN", re.compile(r"\b(?=[A-HJ-NPR-Z0-9]*\d)(?=[A-HJ-NPR-Z0-9]*[A-HJ-NPR-Z])[A-HJ-NPR-Z0-9]{17}\b")),
    # Current UK format (AB12 CDE) matches in any case: two letters directly
    # followed by two digits and three letters rarely occurs in ordinary text.
    # The older prefix format (A123 BCD) stays uppercase-only, because in
    # lowercase it matches car talk such as "my x5 has" or "the a4 and".
    # Some uppercase tokens (e.g. "A4 4WD" as a postcode) still over-redact,
    # which fails privacy-safe.
    ("REGISTRATION", re.compile(r"\b((?i:[A-Z]{2}\d{2}\s?[A-Z]{3})|[A-Z]\d{1,3}\s?[A-Z]{3})\b")),
    ("POSTCODE", re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b")),
    # Separators only between digits, so the space after a number is kept (#37).
    ("PHONE", re.compile(r"(?<![\w+])(\+44\s?\(?0?\)?|0)\d(?:[\s-]?\d){8,9}(?!\d)")),
    # Names introduced by a cue phrase, e.g. "my name is Jane Smith".
    ("NAME", re.compile(r"(?i:\b(my name is|i am called|this is|ask for)\s+)([A-Z][a-z]+(\s[A-Z][a-z]+)?)")),
)


@dataclass(frozen=True)
class RedactionResult:
    text: str
    redacted_types: tuple[str, ...]


def redact(text: str) -> RedactionResult:
    """Replace obvious PII with typed placeholders such as [REDACTED_EMAIL]."""
    found: list[str] = []
    for label, pattern in PII_PATTERNS:
        placeholder = f"[REDACTED_{label}]"
        if label == "NAME":
            text, count = pattern.subn(lambda m: f"{m.group(1)} {placeholder}", text)
        else:
            text, count = pattern.subn(placeholder, text)
        if count:
            found.append(label)
    return RedactionResult(text=text, redacted_types=tuple(found))
