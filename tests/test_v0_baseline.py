"""Regression tests for the reconstructed V0 keyword baseline (slides 15-16)."""

import pytest

from v0_baseline.manuel_ai_prototype_demo import (
    DEMO_CASES,
    TriageRequest,
    triage,
)


@pytest.mark.parametrize(("description", "expected"), DEMO_CASES)
def test_v0_reproduces_assessment_001_routes(description: str, expected: str) -> None:
    result = triage(TriageRequest(make="Ford", model="Focus", description=description))
    assert result.urgency == expected
    assert result.human_approval_required is True


def test_v0_rejects_empty_description() -> None:
    with pytest.raises(ValueError):
        triage(TriageRequest(make="Ford", model="Focus", description="   "))
