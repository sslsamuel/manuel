"""Manuel AI V0 baseline — keyword routing prototype (RECONSTRUCTION).

Provenance
----------
The original Assessment 001 script (``manuel_ai_prototype_demo.py``) was not
retained. This file is a reconstruction made on 2026-12-24 from the code shown
on Assessment 001 slide 15 ("Appendix C — core routing logic") and the three
executed cases on slide 16 ("Appendix D"). Control flow, route names, field
names and the three demonstration cases follow the slides. The exact contents
of ``SAFETY_TERMS`` and ``SYSTEM_TERMS`` were not shown on the slides, so the
small term dictionaries below are reconstructed and kept deliberately minimal.

This is a rule-based control-flow prototype, not a diagnostic or ML model. It
is kept unchanged after reconstruction as the V0 comparison baseline for V1.

Usage:
    python v0_baseline/manuel_ai_prototype_demo.py > v0_baseline/prototype_output.jsonl
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass

URGENT = "URGENT_MANUAL_REVIEW"
ROUTINE = "ROUTINE_DIAGNOSTIC"
MORE_INFO = "MORE_INFORMATION_NEEDED"

MAX_DESCRIPTION_LENGTH = 1000

# Safety terms are checked first; any match escalates to manual review.
SAFETY_TERMS: dict[str, str] = {
    "brake": "braking",
    "steering": "steering",
    "smoke": "fire/smoke",
    "fuel leak": "fuel system",
    "overheat": "cooling",
}

# Supported system terms -> (system, provisional resource).
SYSTEM_TERMS: dict[str, tuple[str, str]] = {
    "air conditioning": ("climate control", "climate-control diagnostic bay"),
    "battery": ("electrical", "electrical diagnostic bay"),
    "exhaust": ("exhaust", "general diagnostic bay"),
    "tyre": ("tyres", "tyre bay"),
    "clutch": ("transmission", "transmission technician"),
}


@dataclass(frozen=True)
class TriageRequest:
    make: str
    model: str
    description: str


@dataclass(frozen=True)
class TriageResult:
    urgency: str
    provisional_resource: str
    human_approval_required: bool
    system: str | None = None


def validate(request: TriageRequest) -> None:
    if not request.make.strip() or not request.model.strip():
        raise ValueError("make and model are required")
    if not request.description.strip():
        raise ValueError("description is required")
    if len(request.description) > MAX_DESCRIPTION_LENGTH:
        raise ValueError("description too long")


# Safety rules are evaluated before ordinary routing.
def triage(request: TriageRequest) -> TriageResult:
    validate(request)
    text = request.description.casefold()
    for term, system in SAFETY_TERMS.items():
        if term in text:
            return TriageResult(
                urgency=URGENT,
                system=system,
                provisional_resource="technician review",
                human_approval_required=True,
            )
    for term, (system, resource) in SYSTEM_TERMS.items():
        if term in text:
            return TriageResult(
                urgency=ROUTINE,
                system=system,
                provisional_resource=resource,
                human_approval_required=True,
            )
    return TriageResult(
        urgency=MORE_INFO,
        provisional_resource="service-advisor clarification",
        human_approval_required=True,
    )


DEMO_CASES: list[tuple[str, str]] = [
    ("Brake pedal feels spongy", URGENT),
    ("Air conditioning is not cold", ROUTINE),
    ("It makes a funny noise sometimes", MORE_INFO),
]


def main() -> int:
    passed = 0
    for description, expected in DEMO_CASES:
        result = triage(TriageRequest(make="Ford", model="Focus", description=description))
        ok = result.urgency == expected
        passed += ok
        print(json.dumps({"input": description, "expected": expected, "result": asdict(result), "passed": ok}))
    print(json.dumps({"summary": {"cases": len(DEMO_CASES), "checks_passed": passed}}))
    return 0 if passed == len(DEMO_CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
