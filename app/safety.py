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

# Words describing a brake that is not working properly.
_BRAKE_FAULT = r"(fail\w*|not working|stopp?ed working|spongy|soft|sink\w*|weak|gone|lost|no response|unresponsive|barely)"

SAFETY_RULES: tuple[tuple[ReasonCode, re.Pattern[str]], ...] = (
    (
        ReasonCode.SAFETY_BRAKING_IMPAIRMENT,
        re.compile(
            rf"\bbrak(e|es|ing)\b[^.!?\n]{{0,40}}\b{_BRAKE_FAULT}"
            rf"|\b(no|lost|losing|lose|failed)\s+(the\s+)?brakes?\b"
            r"|\bpedal\b[^.!?\n]{0,30}\b(to|on|hits?) the floor\b"
            r"|\b(can'?t|cannot|couldn'?t|won'?t)\s+stop\b",
            _FLAGS,
        ),
    ),
    (
        ReasonCode.SAFETY_STEERING_IMPAIRMENT,
        re.compile(
            r"\bsteering\b[^.!?\n]{0,40}\b(lock\w*|seiz\w*|jam\w*|fail\w*|stiff|very heavy|loose|not working|went|gone)\b"
            r"|\b(can'?t|cannot|couldn'?t)\s+steer\b",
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
            r"|\bsmell\w*\s+(of\s+)?(fuel|petrol|diesel)\b",
            _FLAGS,
        ),
    ),
    (
        ReasonCode.SAFETY_SMOKE_OR_FIRE,
        re.compile(r"\bsmok(e|es|ing|y)\b|\bfire\b|\bflames?\b|\bon fire\b|\bsparks?\b", _FLAGS),
    ),
    (
        ReasonCode.SAFETY_OVERHEATING,
        re.compile(
            r"\bover-?heat\w*\b"
            r"|\btemp(erature)?\s+(gauge|needle)\b[^.!?\n]{0,30}\b(red|high|max\w*|top)\b"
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


def screen(request: IntakeRequest) -> SafetyScreenResult:
    """Return every matching red-flag reason code (empty if none matched)."""
    codes = [code for code, pattern in SAFETY_RULES if pattern.search(request.description)]
    if RED_WARNING_LIGHTS.intersection(request.warning_lights):
        codes.append(ReasonCode.SAFETY_RED_WARNING_LIGHT)
    return SafetyScreenResult(reason_codes=tuple(codes))
