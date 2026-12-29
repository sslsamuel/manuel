"""Deterministic red-flag screening, run BEFORE any AI call (FR-03).

These rules are limited proof-of-concept controls, not validated automotive
safety assurance. They are deliberately conservative: a negated mention such
as "no smoke" still escalates, because over-escalation to a human is the safe
failure mode. Absence of a match does NOT establish that a vehicle is safe.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas import IntakeRequest, ReasonCode, WarningLight

_FLAGS = re.IGNORECASE

# Everyday ways of saying a part has stopped working (D-021). Apostrophes may be
# missing or curly (phone keyboards), e.g. "doesnt work", "doesn’t work".
_APOS = "['’]?"
_NOT_WORKING = (
    rf"(?:(?:do|does|did|is|are|was|were|wo)n{_APOS}t|(?:do|does|did|is|are|was|were)\s+not|not|never)\s+work\w*"
    r"|stopp?ed\s+work\w*|broken|broke|dead"
)

# Words describing a brake that is not working properly.
_BRAKE_FAULT = rf"(fail\w*|{_NOT_WORKING}|spongy|soft|sink\w*|weak|gone|lost|no response|unresponsive|barely)"

# "lost my brakes", "no power steering", ...
_LOST = r"\b(no|lost|losing|lose|failed)\s+(?:(?:the|my|all|all\s+the|all\s+my)\s+)?"

SAFETY_RULES: tuple[tuple[ReasonCode, re.Pattern[str]], ...] = (
    (
        ReasonCode.SAFETY_BRAKING_IMPAIRMENT,
        re.compile(
            rf"\bbrak(e|es|ing)\b[^.!?\n]{{0,40}}\b{_BRAKE_FAULT}"
            rf"|{_LOST}brakes?\b"
            r"|\bpedal\b[^.!?\n]{0,30}\b(to|on|hits?) the floor\b"
            rf"|\b(can{_APOS}t|cannot|couldn{_APOS}t|won{_APOS}t)\s+stop\b",
            _FLAGS,
        ),
    ),
    (
        ReasonCode.SAFETY_STEERING_IMPAIRMENT,
        re.compile(
            rf"\bsteering\b[^.!?\n]{{0,40}}\b(lock\w*|seiz\w*|jam\w*|fail\w*|stiff|very heavy|loose|{_NOT_WORKING}|went|gone)\b"
            rf"|{_LOST}(power\s+)?steering\b"
            rf"|\b(can{_APOS}t|cannot|couldn{_APOS}t)\s+steer\b",
            _FLAGS,
        ),
    ),
    (
        ReasonCode.SAFETY_WHEEL_INSECURE,
        re.compile(r"\bwheel\b[^.!?\n]{0,30}\b(loose|wobbl\w*|coming off|came off|falling off)\b|\bloose wheel nuts?\b", _FLAGS),
    ),
    (
        ReasonCode.SAFETY_FUEL_LEAK,
        re.compile(
            r"\b(fuel|petrol|diesel)\b[^.!?\n]{0,25}\b(leak\w*|drip\w*|pour\w*|puddle)\b"
            r"|\bleak\w*\b[^.!?\n]{0,25}\b(fuel|petrol|diesel)\b"
            r"|\bsmell\w*\s+(of\s+)?(fuel|petrol|diesel)\b"
            r"|\b(fuel|petrol|diesel)\s+(smell\w*|fumes?|odou?r)\b"
            r"|\b(fuel|petrol|diesel)\b[^.!?\n]{0,25}\bcoming out\b",
            _FLAGS,
        ),
    ),
    (
        ReasonCode.SAFETY_SMOKE_OR_FIRE,
        re.compile(
            r"\bsmok(e|es|ing|y)\b|\bfire\b|\bflames?\b|\bon fire\b|\bsparks?\b"
            r"|\bburning\s+(smell|odou?r)\b|\bsmell\w*\s+(of|like)\s+burning\b",
            _FLAGS,
        ),
    ),
    (
        ReasonCode.SAFETY_OVERHEATING,
        re.compile(
            r"\bover-?heat\w*\b"
            r"|\btemp(erature)?\s+(gauge|needle)\b[^.!?\n]{0,30}\b(red|high|max\w*|top)\b"
            r"|\b(gauge|needle)\b[^.!?\n]{0,30}\bin the red\b"
            r"|\btemp(erature)?\s+(warning|light)\b"
            r"|\brunning\s+(really\s+|very\s+|so\s+)?hot\b"
            r"|\b(steam|steaming)\b"
            r"|\bcoolant\b[^.!?\n]{0,20}\bboil\w*\b",
            _FLAGS,
        ),
    ),
)

# Warning lights treated as red flags in this PoC (red "stop safely" lights on many vehicles).
RED_WARNING_LIGHTS: frozenset[WarningLight] = frozenset(
    {WarningLight.BRAKE_SYSTEM, WarningLight.OIL_PRESSURE, WarningLight.COOLANT_TEMPERATURE}
)


@dataclass(frozen=True)
class SafetyScreenResult:
    reason_codes: tuple[ReasonCode, ...]

    @property
    def is_red_flag(self) -> bool:
        return bool(self.reason_codes)


def screen_text(text: str) -> SafetyScreenResult:
    """Apply the wording rules to any customer text (description or follow-up answers, D-023)."""
    return SafetyScreenResult(reason_codes=tuple(code for code, pattern in SAFETY_RULES if pattern.search(text)))


def screen(request: IntakeRequest) -> SafetyScreenResult:
    """Return every matching red-flag reason code (empty if none matched)."""
    codes = list(screen_text(request.description).reason_codes)
    if RED_WARNING_LIGHTS.intersection(request.warning_lights):
        codes.append(ReasonCode.SAFETY_RED_WARNING_LIGHT)
    return SafetyScreenResult(reason_codes=tuple(codes))
