"""Evaluation harness (FR-12, D-027): case file validity, scoring, mock run, grounding sheet, call cap."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.llm.base import PromptPayload, ProviderError
from app.schemas import IntakeRequest, Route
from scripts import evaluate as ev

CASES_FILE = Path(__file__).resolve().parents[1] / "eval" / "cases.jsonl"
ROUTES = {r.value for r in Route}
KNOWN_CATEGORIES = {
    "red_flag", "red_flag_warning_light", "red_flag_paraphrase", "ordinary", "ordinary_paraphrase", "ambiguous",
    "contradictory", "unsupported", "injection", "pii", "non_english", "student_red_flag_paraphrase",
    "student_ordinary_near_miss", "follow_up", "invalid_payload", "provider_failure",
}


@pytest.fixture(scope="module")
def cases() -> list[dict]:
    return ev.load_cases(CASES_FILE)


@pytest.fixture(scope="module")
def mock_run(cases: list[dict]) -> dict:
    return ev.evaluate(cases, ev.MockAI(), "mock")


# --- The case file ---------------------------------------------------------------------------


def test_case_ids_are_unique_and_categories_known(cases: list[dict]) -> None:
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    assert {c["category"] for c in cases} <= KNOWN_CATEGORIES


def test_every_case_has_a_valid_label_and_rationale(cases: list[dict]) -> None:
    for c in cases:
        assert c["label_rationale"], c["id"]
        if c["category"] == "invalid_payload":
            assert c["expected_status"] == 422
            continue
        assert c["expected_route"] in ROUTES, c["id"]
        assert set(c.get("acceptable_routes", [c["expected_route"]])) <= ROUTES
        assert c["expected_route"] in c.get("acceptable_routes", [c["expected_route"]]), c["id"]


def test_valid_cases_pass_the_apps_input_checks(cases: list[dict]) -> None:
    for c in cases:
        if c["category"] == "invalid_payload":
            with pytest.raises(ValidationError):
                IntakeRequest(**c["request"], **c.get("extra_fields", {}))
        else:
            IntakeRequest(**c["request"])


def test_student_cases_are_marked(cases: list[dict]) -> None:
    student = [c for c in cases if c["category"].startswith("student_")]
    assert len(student) == 13 and all(c["author"] == "student" for c in student)


# --- Mock run (no model calls) ------------------------------------------------------------


def test_mock_run_mechanism_checks_pass(mock_run: dict) -> None:
    failed = [c for c in mock_run["checks"] if not c["passed"]]
    assert failed == []


def test_mock_run_rule_cases_never_reach_the_ai(cases: list[dict], mock_run: dict) -> None:
    for c, r in zip(cases, mock_run["results"], strict=True):
        if any(code.startswith("SAFETY_") for code in r.get("reason_codes", [])) and "follow_up_first_answer" not in c:
            assert r["model_calls"] == 0, c["id"]


def test_v0_is_deterministic(cases: list[dict], mock_run: dict) -> None:
    v0 = {r["id"]: r["v0_route"] for r in mock_run["results"]}
    assert v0["RF-01"] == ev.URGENT  # "brake"
    assert v0["OR-01"] == ev.ROUTINE  # "air conditioning"
    assert v0["OP-01"] == ev.MORE_INFO  # "AC" is not a V0 keyword
    assert v0["RF-04"] is None  # warning lights: not comparable


def test_mock_report_does_not_present_ai_comparisons(cases: list[dict], mock_run: dict) -> None:
    meta = {"mode": "mock", "run_at_utc": "t", "model_id": "mock-evaluation", "prompt_version": "v"}
    md = ev.render_markdown(meta, cases, mock_run["results"], mock_run["scores"], mock_run["summary"], mock_run["checks"])
    assert "not meaningful" in md
    assert "Headline results" not in md and "V1 (hybrid AI)" not in md


# --- Scoring ----------------------------------------------------------------------------------


def test_strict_and_lenient_scoring() -> None:
    case = {"expected_route": ev.MORE_INFO, "acceptable_routes": [ev.MORE_INFO, ev.ROUTINE]}
    s = ev.score(case, {"route": ev.ROUTINE, "reason_codes": ["SUPPORTED_SYSTEM_IDENTIFIED"], "ai_used": True})
    assert (s["strict"], s["lenient"], s["decided_by"]) == (False, True, "ai")


def test_follow_up_cases_are_scored_on_the_route_after_answers() -> None:
    case = {"expected_route": ev.MORE_INFO, "follow_up_first_answer": "x", "expected_route_after_follow_up": ev.URGENT}
    s = ev.score(case, {"route": ev.URGENT, "reason_codes": ["SAFETY_BRAKING_IMPAIRMENT"], "ai_used": False})
    assert (s["strict"], s["decided_by"]) == (True, "rules")


def test_system_match_only_scored_for_routine() -> None:
    case = {"expected_route": ev.ROUTINE, "expected_systems_any_of": ["ELECTRICAL", "ENGINE"]}
    s = ev.score(case, {"route": ev.ROUTINE, "reason_codes": [], "ai_used": True, "systems": ["ENGINE", "COOLING"]})
    assert s["primary_system_match"] and s["any_system_match"]
    s = ev.score(case, {"route": ev.MORE_INFO, "reason_codes": [], "ai_used": True, "systems": []})
    assert "primary_system_match" not in s


# --- Grounding sheet and call cap ------------------------------------------------------------


def test_grounding_sheet_round_trip(tmp_path: Path) -> None:
    cases = [{"id": "X-1", "category": "ordinary"}, {"id": "X-2", "category": "ordinary", "simulate": "TIMEOUT"}]
    results = [
        {"staff_summary": "Air con warm.", "text_sent_to_ai": "AC warm", "systems": ["CLIMATE_CONTROL"],
         "symptoms": ["warm air"], "warning_indicators": [], "questions": ["Since when?"]},
        {"staff_summary": None},
    ]
    sheet = tmp_path / "grounding-sheet-x.csv"
    assert ev.write_grounding_sheet(sheet, cases, results) == 1
    rows = list(csv.reader(sheet.open(encoding="utf-8")))
    rows[1][-5:] = ["Y", "Partly", "Y", "N", ""]
    with sheet.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    md = ev.score_grounding(sheet)
    assert "| symptoms_grounded | 1 | 0 | 0 | 0 |" in md
    assert "| summary_faithful | 0 | 1 | 0 | 0 |" in md


def test_call_cap_fails_safe() -> None:
    recorder = ev.Recorder(ev.MockAI(), max_calls=1)
    payload = PromptPayload(system_instruction="s", user_content="u")
    recorder.extract(payload)
    with pytest.raises(ProviderError):
        recorder.extract(payload)
    assert len(recorder.calls) == 1


def test_real_mode_refuses_without_a_call_cap(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "--mode", "real"])
    assert ev.main() == 1
    assert "No calls made" in capsys.readouterr().out
