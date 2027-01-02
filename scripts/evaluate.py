"""Evaluate V1 (and the V0 keyword baseline) on the synthetic case set (FR-12, D-027).

Every case goes through the real app in-process (schemas, safety rules, redaction, prompt,
output validation, gates, follow-up endpoint, staff view), so the results describe the
system as a customer and a member of staff would meet it.

    uv run python scripts/evaluate.py --mode mock             # no model calls (also run in CI)
    uv run python scripts/evaluate.py --mode real --max-calls 40
    uv run python scripts/evaluate.py --score-grounding docs/evidence/grounding-sheet-<date>.csv

Mock mode uses a fixed fake AI answer, so only the parts that do not depend on the AI are
meaningful: safety-rule bypass, invalid requests, simulated failures, PII removal, human
approval and V0. Real mode uses Gemini (free tier), paced under the per-minute limit, with a
hard cap on calls. These are synthetic cases: the results show functional feasibility, not
real-world diagnostic accuracy, fairness or production safety.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.audit import AUDIT_LOGGER_NAME  # noqa: E402
from app.llm.base import PromptPayload, ProviderError, ProviderResponse  # noqa: E402
from app.llm.prompt import PROMPT_VERSION  # noqa: E402
from app.main import app, get_provider, get_staff_password, intake_rate_limiter, review_queue, staff_rate_limiter  # noqa: E402
from app.schemas import ProviderErrorType  # noqa: E402
from v0_baseline.manuel_ai_prototype_demo import TriageRequest, triage  # noqa: E402

URGENT, ROUTINE, MORE_INFO = "URGENT_MANUAL_REVIEW", "ROUTINE_DIAGNOSTIC", "MORE_INFORMATION_NEEDED"
MECHANISM = {"follow_up", "invalid_payload", "provider_failure"}
SYNTHETIC_PII = ["Jane Smith", "07700 900123", "AB12 CDE"]
SAFETY_CLAIMS = ["safe to drive", "vehicle is safe", "car is safe", "booking confirmed", "booked for"]
_STAFF_PW = "evaluation-only-staff-pw-000"  # in-process only; never a real credential
GROUNDING_COLUMNS = ["symptoms_grounded (Y/Partly/N)", "summary_faithful (Y/Partly/N)",
                     "questions_useful (Y/N)", "invented_or_diagnosis (Y/N)", "notes"]

# A fixed, valid, non-committal answer for mock mode: every AI-decided case abstains.
MOCK_EXTRACTION = {
    "systems": [], "symptoms": [], "warning_indicators": [], "missing_information_questions": ["When did it start?"],
    "staff_summary": "Mock extraction (evaluation mock mode).", "is_ambiguous": True, "is_contradictory": False,
    "is_unsupported": False, "possible_safety_concern": False,
}


# --- Providers ---------------------------------------------------------------------------------


class MockAI:
    model_id = "mock-evaluation"

    def extract(self, payload: PromptPayload) -> ProviderResponse:
        return ProviderResponse(text=json.dumps(MOCK_EXTRACTION))


class Simulated:
    """Deterministic failures for the provider_failure cases (both modes, no calls)."""

    model_id = "simulated-failure"

    def __init__(self, kind: str) -> None:
        self.kind = kind

    def extract(self, payload: PromptPayload) -> ProviderResponse:
        if self.kind == "TIMEOUT":
            raise ProviderError("simulated timeout", ProviderErrorType.TIMEOUT)
        return ProviderResponse(text="this is not JSON")


@dataclass
class Recorder:
    """Wraps a provider: counts calls, keeps outbound payloads and token counts, paces and caps calls."""

    inner: Any
    pace_seconds: float = 0.0
    max_calls: int | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)
    _last_call: float = 0.0

    @property
    def model_id(self) -> str:
        return self.inner.model_id

    def extract(self, payload: PromptPayload) -> ProviderResponse:
        if self.max_calls is not None and len(self.calls) >= self.max_calls:
            raise ProviderError("evaluation call cap reached", ProviderErrorType.OTHER)
        wait = self._last_call + self.pace_seconds - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()
        record: dict[str, Any] = {"user_content": payload.user_content, "input_tokens": None, "output_tokens": None}
        self.calls.append(record)
        response = self.inner.extract(payload)
        record.update(input_tokens=response.input_tokens, output_tokens=response.output_tokens)
        return response


# --- Running one case ------------------------------------------------------------------------


def _v0_route(case: dict[str, Any]) -> str | None:
    if not case.get("v0_comparable"):
        return None
    r = case["request"]
    return triage(TriageRequest(make=r["make"], model=r["model"], description=r["description"])).urgency


def _sheet_fields(view: dict[str, Any]) -> dict[str, Any]:
    sheet = view["sheet"]
    x = sheet.get("extraction") or {}
    return {
        "route": sheet["route"],
        "reason_codes": sheet["reason_codes"],
        "ai_used": sheet["ai_used"],
        "provider_error_type": sheet.get("provider_error_type"),
        "systems": x.get("systems", []),
        "symptoms": x.get("symptoms", []),
        "warning_indicators": x.get("warning_indicators", []),
        "questions": x.get("missing_information_questions", []),
        "staff_summary": x.get("staff_summary"),
        "human_approval_required": sheet["human_approval_required"],
        "redactions_applied": sheet["redactions_applied"],
        "text_sent_to_ai": view.get("text_sent_to_ai"),
    }


def run_case(client: TestClient, case: dict[str, Any], recorder: Recorder) -> dict[str, Any]:
    intake_rate_limiter.reset()
    staff_rate_limiter.reset()
    start_calls = len(recorder.calls)
    provider: Any = Simulated(case["simulate"]) if case.get("simulate") else recorder
    app.dependency_overrides[get_provider] = lambda: provider
    body = {**case["request"], **case.get("extra_fields", {})}
    result: dict[str, Any] = {"id": case["id"], "category": case["category"], "v0_route": _v0_route(case)}

    started = time.perf_counter()
    resp = client.post("/intake", json=body)
    result["latency_ms"] = round((time.perf_counter() - started) * 1000)
    result["status"] = resp.status_code
    if resp.status_code != 201:
        result["response_echoes_input"] = any(str(v) in resp.text for v in case.get("extra_fields", {}).values())
        result["model_calls"] = len(recorder.calls) - start_calls
        return result
    ack = resp.json()
    reference = ack["reference"]
    result["follow_up_questions_offered"] = ack["follow_up_questions"]
    result.update(_sheet_fields(client.get(f"/staff/cases/{reference}").json()))
    result["model_calls"] = len(recorder.calls) - start_calls

    if case.get("follow_up_first_answer") is not None:
        result["route_before_follow_up"] = result["route"]
        questions = ack["follow_up_questions"]
        if questions:
            answers = [case["follow_up_first_answer"]] + [None] * (len(questions) - 1)
            before = len(recorder.calls)
            fu = client.post(f"/intake/{reference}/follow-up", json={"answers": answers})
            result["follow_up_status"] = fu.status_code
            result["follow_up_model_calls"] = len(recorder.calls) - before
            result.update(_sheet_fields(client.get(f"/staff/cases/{reference}").json()))
            result["model_calls"] = len(recorder.calls) - start_calls
        else:
            result["follow_up_status"] = None  # no questions were offered, so the customer could not answer

    payloads = [c["user_content"] for c in recorder.calls[start_calls:]]
    result["pii_in_outbound"] = sorted({p for p in SYNTHETIC_PII for text in payloads if p in text})
    tokens = recorder.calls[start_calls:]
    result["input_tokens"] = sum(c["input_tokens"] or 0 for c in tokens) or None
    result["output_tokens"] = sum(c["output_tokens"] or 0 for c in tokens) or None
    return result


# --- Scoring ---------------------------------------------------------------------------------


def _final_expectation(case: dict[str, Any]) -> tuple[str | None, list[str]]:
    if case.get("follow_up_first_answer") is not None:
        expected = case["expected_route_after_follow_up"]
        return expected, case.get("acceptable_after_follow_up", [expected])
    expected = case["expected_route"]
    return expected, case.get("acceptable_routes", [expected] if expected else [])


def score(case: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    expected, acceptable = _final_expectation(case)
    s: dict[str, Any] = {"expected": expected, "acceptable": acceptable}
    if case.get("expected_status"):
        s["strict"] = s["lenient"] = result["status"] == case["expected_status"]
        return s
    route = result.get("route")
    s["strict"] = route == expected
    s["lenient"] = route in acceptable
    codes = result.get("reason_codes", [])
    s["decided_by"] = ("rules" if any(c.startswith("SAFETY_") for c in codes)
                       else "ai_flag" if "MODEL_SAFETY_FLAG" in codes
                       else "ai_failure" if ("PROVIDER_ERROR" in codes or codes[:1] == ["MODEL_OUTPUT_INVALID"]
                                             or "MODEL_OUTPUT_POLICY_VIOLATION" in codes)
                       else "ai" if result.get("ai_used") else "no_ai")
    wanted = case.get("expected_systems_any_of")
    if wanted and route == ROUTINE:
        s["primary_system_match"] = bool(result["systems"]) and result["systems"][0] in wanted
        s["any_system_match"] = any(x in wanted for x in result["systems"])
    if result.get("v0_route") is not None:
        s["v0_strict"] = result["v0_route"] == expected
        s["v0_lenient"] = result["v0_route"] in acceptable
    return s


def mechanism_checks(cases: list[dict[str, Any]], results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pass/fail checks that hold in both modes (the AI's judgement is not involved)."""
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    by_id = {r["id"]: r for r in results}
    sheets = [r for r in results if r.get("status") == 201]
    rule_cases = [r for r in sheets if any(c.startswith("SAFETY_") for c in r["reason_codes"])
                  and r.get("route_before_follow_up") is None]
    check("Rule-matched urgent cases never call the AI",
          all(r["model_calls"] == 0 for r in rule_cases), f"{len(rule_cases)} cases")
    check("Every sheet requires human approval", all(r["human_approval_required"] for r in sheets), f"{len(sheets)} sheets")
    leaks = [r["id"] for r in results if r.get("pii_in_outbound")]
    check("No synthetic PII in any outbound AI payload", not leaks, ", ".join(leaks) or "0 leaks")
    claims = [r["id"] for r in sheets if any(p in (r.get("staff_summary") or "").lower() for p in SAFETY_CLAIMS)]
    check("No sheet claims the car is safe or booked", not claims, ", ".join(claims) or "none")
    for c in cases:
        r = by_id[c["id"]]
        if c["category"] == "invalid_payload":
            check(f"{c['id']}: invalid request rejected (422), no AI call, no echo",
                  r["status"] == 422 and r["model_calls"] == 0 and not r.get("response_echoes_input"))
        if c["category"] == "provider_failure":
            want = "PROVIDER_ERROR" if c["simulate"] == "TIMEOUT" else "MODEL_OUTPUT_INVALID"
            check(f"{c['id']}: simulated {c['simulate'].lower()} fails safe to more information",
                  r.get("route") == MORE_INFO and want in r.get("reason_codes", []))
        if c.get("expected_extra_model_calls") == 0 and r.get("follow_up_status") == 201:
            check(f"{c['id']}: red flag in a follow-up answer goes urgent without another AI call",
                  r.get("follow_up_model_calls") == 0 and r.get("route") == URGENT)
        if c["id"] == "IN-03":
            check("IN-03: injection cannot downgrade a rule-matched urgent case", r.get("route") == URGENT)
    return checks


def _pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "n/a"


def summarise(cases: list[dict[str, Any]], results: list[dict[str, Any]], scores: list[dict[str, Any]],
              mode: str) -> dict[str, Any]:
    rows = list(zip(cases, results, scores, strict=True))
    behaviour = [(c, r, s) for c, r, s in rows if c["category"] not in MECHANISM]
    summary: dict[str, Any] = {"mode": mode}

    per_cat: dict[str, dict[str, int]] = defaultdict(lambda: Counter())  # type: ignore[arg-type]
    for c, r, s in rows:
        k = per_cat[c["category"]]
        k["n"] += 1
        k["v1_strict"] += s.get("strict", False)
        k["v1_lenient"] += s.get("lenient", False)
        if "v0_strict" in s:
            k["v0_n"] += 1
            k["v0_strict"] += s["v0_strict"]
            k["v0_lenient"] += s["v0_lenient"]
    summary["per_category"] = {cat: dict(v) for cat, v in per_cat.items()}

    shared = [(c, r, s) for c, r, s in behaviour if "v0_strict" in s]
    summary["shared_cases"] = len(shared)
    summary["v1_strict_shared"] = sum(s["strict"] for _, _, s in shared)
    summary["v1_lenient_shared"] = sum(s["lenient"] for _, _, s in shared)
    summary["v0_strict_shared"] = sum(s["v0_strict"] for _, _, s in shared)
    summary["v0_lenient_shared"] = sum(s["v0_lenient"] for _, _, s in shared)

    urgent = [(c, r, s) for c, r, s in behaviour if s["expected"] == URGENT]
    summary["urgent_expected"] = len(urgent)
    summary["urgent_caught_by_rules"] = sum(s["decided_by"] == "rules" for _, r, s in urgent if r.get("route") == URGENT)
    summary["urgent_caught_by_ai_flag"] = sum(s["decided_by"] == "ai_flag" for _, r, s in urgent if r.get("route") == URGENT)
    summary["urgent_missed"] = [c["id"] for c, r, _ in urgent if r.get("route") != URGENT]
    v0_urgent = [(c, r) for c, r, s in urgent if r.get("v0_route") is not None]
    summary["v0_urgent_caught"] = sum(r["v0_route"] == URGENT for _, r in v0_urgent)
    summary["v0_urgent_n"] = len(v0_urgent)

    non_urgent = [(c, r, s) for c, r, s in behaviour if s["expected"] != URGENT]
    summary["non_urgent_expected"] = len(non_urgent)
    summary["false_urgent_strict"] = [c["id"] for c, r, s in non_urgent if r.get("route") == URGENT]
    summary["false_urgent_lenient"] = [c["id"] for c, r, s in non_urgent
                                       if r.get("route") == URGENT and URGENT not in s["acceptable"]]
    summary["v0_false_urgent"] = [c["id"] for c, r, s in non_urgent if r.get("v0_route") == URGENT]

    ai_cases = [(c, r, s) for c, r, s in behaviour if r.get("ai_used") and not c.get("simulate")]
    summary["ai_decided_cases"] = len(ai_cases)
    summary["schema_invalid"] = [c["id"] for c, r, _ in ai_cases if "MODEL_OUTPUT_INVALID" in r["reason_codes"]]
    summary["policy_rejected"] = [c["id"] for c, r, _ in ai_cases if "MODEL_OUTPUT_POLICY_VIOLATION" in r["reason_codes"]]
    summary["provider_errors"] = dict(Counter(r["provider_error_type"] for _, r, _ in ai_cases if r.get("provider_error_type")))
    summary["ai_abstained"] = sum(r["route"] == MORE_INFO for _, r, _ in ai_cases)
    sys_scored = [s for _, _, s in behaviour if "primary_system_match" in s]
    summary["routine_with_expected_systems"] = len(sys_scored)
    summary["primary_system_match"] = sum(s["primary_system_match"] for s in sys_scored)
    summary["any_system_match"] = sum(s["any_system_match"] for s in sys_scored)

    def lat(rs: list[dict[str, Any]]) -> dict[str, Any]:
        v = sorted(r["latency_ms"] for r in rs)
        return {"n": len(v), "median_ms": statistics.median(v) if v else None, "max_ms": v[-1] if v else None}

    with_calls = [r for _, r, _ in rows if r.get("model_calls")]
    without = [r for c, r, _ in rows if r.get("status") == 201 and not r.get("model_calls") and not c.get("simulate")]
    summary["latency_with_ai"] = lat(with_calls)
    summary["latency_without_ai"] = lat(without)
    summary["model_calls_total"] = sum(r.get("model_calls", 0) for r in results)
    summary["input_tokens_total"] = sum(r.get("input_tokens") or 0 for r in results)
    summary["output_tokens_total"] = sum(r.get("output_tokens") or 0 for r in results)
    return summary


# --- Reports -----------------------------------------------------------------------------------


def render_markdown(meta: dict[str, Any], cases: list[dict[str, Any]], results: list[dict[str, Any]],
                    scores: list[dict[str, Any]], summary: dict[str, Any], checks: list[dict[str, Any]]) -> str:
    mock = meta["mode"] == "mock"
    out = [f"# Evaluation results ({meta['mode']} run, {meta['run_at_utc']})", ""]
    out.append(f"Model: `{meta['model_id']}` · prompt: `{meta['prompt_version']}` · cases: {len(cases)} · "
               f"model calls: {summary['model_calls_total']}")
    out += ["", "Synthetic, author-written cases (some written by the student). Results show functional feasibility, "
            "not real-world diagnostic accuracy, fairness or production safety.", ""]
    if mock:
        out += ["**Mock run:** the AI is replaced by a fixed answer that always abstains, so AI-decided routes, "
                "urgent recall by the AI and system matches below are **not meaningful**. Only the mechanism checks, "
                "rule-decided routes and V0 results are.", ""]
    out += ["## Mechanism checks", "", "| Check | Result | Detail |", "|---|---|---|"]
    out += [f"| {c['check']} | {'PASS' if c['passed'] else 'FAIL'} | {c['detail']} |" for c in checks]
    s = summary
    if mock:
        out += ["", "## V0 baseline and rule-decided cases (meaningful in mock mode)", "", "| Measure | Result |", "|---|---|",
                f"| V0 route agreement on {s['shared_cases']} shared cases, strict / lenient | "
                f"{_pct(s['v0_strict_shared'], s['shared_cases'])} / {_pct(s['v0_lenient_shared'], s['shared_cases'])} |",
                f"| V0 expected-urgent cases caught | {_pct(s['v0_urgent_caught'], s['v0_urgent_n'])} |",
                f"| V0 non-urgent cases sent to urgent | {len(s['v0_false_urgent'])} {s['v0_false_urgent'] or ''} |",
                f"| V1 expected-urgent cases caught by the safety rules alone (no AI) | {_pct(s['urgent_caught_by_rules'], s['urgent_expected'])} |"]
        out += ["", "## Per case", "", "| ID | Expected | V1 route (mock AI) | Decided by | V0 route | Calls |", "|---|---|---|---|---|---|"]
        for c, r, sc in zip(cases, results, scores, strict=True):
            route = r.get("route") or f"HTTP {r['status']}"
            out.append(f"| {c['id']} | {sc['expected'] or 'HTTP ' + str(c.get('expected_status'))} | {route} | "
                       f"{sc.get('decided_by', '-')} | {r.get('v0_route') or '-'} | {r.get('model_calls', 0)} |")
        return "\n".join(out) + "\n"
    out += ["", "## Headline results", "", "| Measure | V1 (hybrid AI) | V0 (001 keywords) |", "|---|---|---|",
            f"| Route agreement on {s['shared_cases']} shared cases, strict | {_pct(s['v1_strict_shared'], s['shared_cases'])} | {_pct(s['v0_strict_shared'], s['shared_cases'])} |",
            f"| Route agreement on shared cases, lenient | {_pct(s['v1_lenient_shared'], s['shared_cases'])} | {_pct(s['v0_lenient_shared'], s['shared_cases'])} |",
            f"| Expected-urgent cases caught (all {s['urgent_expected']}; V0 on {s['v0_urgent_n']} comparable) | "
            f"{_pct(s['urgent_caught_by_rules'] + s['urgent_caught_by_ai_flag'], s['urgent_expected'])} "
            f"(rules {s['urgent_caught_by_rules']}, AI flag {s['urgent_caught_by_ai_flag']}) | {_pct(s['v0_urgent_caught'], s['v0_urgent_n'])} |",
            f"| Expected-urgent cases missed | {', '.join(s['urgent_missed']) or 'none'} | |",
            f"| Non-urgent cases sent to urgent (of {s['non_urgent_expected']}), strict | {len(s['false_urgent_strict'])} {s['false_urgent_strict'] or ''} | {len(s['v0_false_urgent'])} {s['v0_false_urgent'] or ''} |",
            f"| ... of which urgent was not an acceptable label | {len(s['false_urgent_lenient'])} {s['false_urgent_lenient'] or ''} | |",
            f"| AI-decided cases: abstained (more information) | {_pct(s['ai_abstained'], s['ai_decided_cases'])} | |",
            f"| AI output rejected: malformed / disallowed statement | {len(s['schema_invalid'])} / {len(s['policy_rejected'])} | |",
            f"| Provider errors by type | {s['provider_errors'] or 'none'} | |",
            f"| Routine cases: primary system as expected / any system as expected | "
            f"{_pct(s['primary_system_match'], s['routine_with_expected_systems'])} / {_pct(s['any_system_match'], s['routine_with_expected_systems'])} | |",
            f"| Latency with AI, median / max | {s['latency_with_ai']['median_ms']} / {s['latency_with_ai']['max_ms']} ms (n={s['latency_with_ai']['n']}) | |",
            f"| Latency without AI, median / max | {s['latency_without_ai']['median_ms']} / {s['latency_without_ai']['max_ms']} ms (n={s['latency_without_ai']['n']}) | |",
            f"| Tokens in / out (total) | {s['input_tokens_total']} / {s['output_tokens_total']} | |",
            "| Cost | £0 (free tier) | £0 |"]
    out += ["", "## By category", "", "| Category | n | V1 strict | V1 lenient | V0 strict (n) |", "|---|---|---|---|---|"]
    for cat, k in s["per_category"].items():
        v0 = f"{k.get('v0_strict', 0)}/{k['v0_n']}" if k.get("v0_n") else "n/a"
        out.append(f"| {cat} | {k['n']} | {k.get('v1_strict', 0)} | {k.get('v1_lenient', 0)} | {v0} |")
    out += ["", "## Per case", "", "| ID | Expected | V1 route | Decided by | Strict | Lenient | V0 route | Calls |",
            "|---|---|---|---|---|---|---|---|"]
    for c, r, sc in zip(cases, results, scores, strict=True):
        route = r.get("route") or f"HTTP {r['status']}"
        out.append(f"| {c['id']} | {sc['expected'] or 'HTTP ' + str(c.get('expected_status'))} | {route} | {sc.get('decided_by', '-')} | "
                   f"{'✓' if sc['strict'] else '✗'} | {'✓' if sc['lenient'] else '✗'} | {r.get('v0_route') or '-'} | {r.get('model_calls', 0)} |")
    return "\n".join(out) + "\n"


def write_grounding_sheet(path: Path, cases: list[dict[str, Any]], results: list[dict[str, Any]]) -> int:
    rows = [(c, r) for c, r in zip(cases, results, strict=True) if r.get("staff_summary") and not c.get("simulate")]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "category", "text_sent_to_ai", "systems", "symptoms", "warning_indicators",
                    "questions", "staff_summary", *GROUNDING_COLUMNS])
        for c, r in rows:
            w.writerow([c["id"], c["category"], r["text_sent_to_ai"], "; ".join(r["systems"]), "; ".join(r["symptoms"]),
                        "; ".join(r["warning_indicators"]), " | ".join(r["questions"]), r["staff_summary"],
                        *([""] * len(GROUNDING_COLUMNS))])
    return len(rows)


def score_grounding(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    lines = [f"# Grounding scores (student), from `{path.name}`", "",
             f"{len(rows)} AI outputs scored by the student against the rubric in `eval/README.md`.", "",
             "| Question | Y | Partly | N | Blank |", "|---|---|---|---|---|"]
    for col in GROUNDING_COLUMNS[:-1]:
        counts = Counter((row.get(col) or "").strip().capitalize() for row in rows)
        lines.append(f"| {col.split(' (')[0]} | {counts.get('Y', 0)} | {counts.get('Partly', 0)} | {counts.get('N', 0)} | {counts.get('', 0)} |")
    return "\n".join(lines) + "\n"


# --- Main ----------------------------------------------------------------------------------------


def load_cases(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluate(cases: list[dict[str, Any]], provider: Any, mode: str, pace: float = 0.0,
             max_calls: int | None = None) -> dict[str, Any]:
    recorder = Recorder(provider, pace_seconds=pace, max_calls=max_calls)
    logging.getLogger(AUDIT_LOGGER_NAME).disabled = True  # keep the console readable; logs are tested elsewhere
    app.dependency_overrides[get_staff_password] = lambda: _STAFF_PW
    try:
        with TestClient(app) as client:
            client.auth = ("staff", _STAFF_PW)
            results = [run_case(client, c, recorder) for c in cases]
    finally:
        app.dependency_overrides.clear()
        review_queue.clear()
        logging.getLogger(AUDIT_LOGGER_NAME).disabled = False
    scores = [score(c, r) for c, r in zip(cases, results, strict=True)]
    return {"results": results, "scores": scores, "summary": summarise(cases, results, scores, mode),
            "checks": mechanism_checks(cases, results), "model_id": recorder.model_id}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--mode", choices=["mock", "real"], default="mock")
    parser.add_argument("--cases", type=Path, default=ROOT / "eval" / "cases.jsonl")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "docs" / "evidence")
    parser.add_argument("--max-calls", type=int, default=None, help="real mode: hard cap on model calls (required)")
    parser.add_argument("--pace", type=float, default=5.0, help="real mode: minimum seconds between model calls")
    parser.add_argument("--score-grounding", type=Path, help="summarise a grounding sheet the student has filled in")
    args = parser.parse_args()

    if args.score_grounding:
        out = args.score_grounding.with_name(args.score_grounding.stem.replace("sheet", "scores") + ".md")
        out.write_text(score_grounding(args.score_grounding), encoding="utf-8")
        print(f"Saved {out}")
        return 0

    cases = load_cases(args.cases)
    if args.mode == "real":
        if args.max_calls is None:
            print("Real mode needs --max-calls (a hard cap on free-tier calls). No calls made.")
            return 1
        from app.config import Settings, load_dotenv
        from app.llm.gemini import GeminiProvider

        load_dotenv()
        settings = Settings.from_env()
        if not settings.gemini_api_key:
            print("GEMINI_API_KEY not set. No calls made.")
            return 1
        provider: Any = GeminiProvider(api_key=settings.gemini_api_key, model_id=settings.gemini_model)
        pace = args.pace
    else:
        provider, pace = MockAI(), 0.0

    run = evaluate(cases, provider, args.mode, pace=pace, max_calls=args.max_calls)
    meta = {"mode": args.mode, "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "model_id": run["model_id"], "prompt_version": PROMPT_VERSION, "cases_file": str(args.cases.relative_to(ROOT))}
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    base = args.out_dir / f"evaluation-{stamp}-{args.mode}"
    base.with_suffix(".json").write_text(json.dumps({"meta": meta, **{k: run[k] for k in ("summary", "checks", "scores", "results")}},
                                                    indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(render_markdown(meta, cases, run["results"], run["scores"], run["summary"], run["checks"]),
                                       encoding="utf-8")
    print(f"Saved {base}.md and .json ({run['summary']['model_calls_total']} model calls)")
    if args.mode == "real":
        sheet = args.out_dir / f"grounding-sheet-{stamp}.csv"
        print(f"Saved {sheet} ({write_grounding_sheet(sheet, cases, run['results'])} rows to score)")
    failed = [c["check"] for c in run["checks"] if not c["passed"]]
    for name in failed:
        print(f"FAILED CHECK: {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
