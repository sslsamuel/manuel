# Staff review flow — real server, real model (2026-12-28)

Issue #14, design v2 (docs/ui-design.md). One run against the real FastAPI server
(`uv run python -m app --port 8766`, `MANUEL_DATA_DIR` set to a temporary folder) with
Gemini `gemini-3.5-flash-lite` on the free tier: 3 intakes, of which 2 called the model
(the braking case was escalated by the safety rules without an AI call).
Requests were sent with curl. Random UUIDs are replaced with placeholders below;
nothing else is edited. All inputs are synthetic (phone number from the Ofcom drama range).

## Inputs (customer side)
1. Ford Focus, 2017, 82,000 miles: "The brake pedal feels spongy and sinks towards the floor. Call me on 07700 900123."
2. Kia Ceed: "The air conditioning only blows warm air, even on the coldest setting. My name is Jane Smith."
3. Vauxhall Corsa: "It makes a funny noise sometimes, not sure where from."

Staff decisions sent: case 1 EDITED (downgrade to ROUTINE_DIAGNOSTIC, 60 min slot);
case 2 APPROVED; case 3 REJECTED (NOT_ENOUGH_INFORMATION); then a second decision on case 2.

## Output
## Customer submits three requests (customer sees acknowledgement only)
{"reference":"<ref-1-urgent>","status":"RECEIVED","message":"Thanks, we've received your request. A member of staff will review it.","safety_notice":"If you think your vehicle may be unsafe, don't drive it. Call the garage."}
{"reference":"<ref-2-routine>","status":"RECEIVED","message":"Thanks, we've received your request. A member of staff will review it.","safety_notice":"If you think your vehicle may be unsafe, don't drive it. Call the garage."}
{"reference":"<ref-3-vague>","status":"RECEIVED","message":"Thanks, we've received your request. A member of staff will review it.","safety_notice":"If you think your vehicle may be unsafe, don't drive it. Call the garage."}

## Staff queue (urgent first; no description text)
[
    {
        "reference": "<ref-1-urgent>",
        "received_at": "2026-12-28T17:34:44+00:00",
        "route": "URGENT_MANUAL_REVIEW",
        "make": "Ford",
        "model": "Focus"
    },
    {
        "reference": "<ref-3-vague>",
        "received_at": "2026-12-28T17:34:54+00:00",
        "route": "MORE_INFORMATION_NEEDED",
        "make": "Vauxhall",
        "model": "Corsa"
    },
    {
        "reference": "<ref-2-routine>",
        "received_at": "2026-12-28T17:34:48+00:00",
        "route": "ROUTINE_DIAGNOSTIC",
        "make": "Kia",
        "model": "Ceed"
    }
]

## Staff opens the routine case
route: ROUTINE_DIAGNOSTIC | reasons: ['SUPPORTED_SYSTEM_IDENTIFIED']
resource: ['Air-conditioning technician (climate-control bay)'] | slot: 60
customer_description: The air conditioning only blows warm air, even on the coldest setting. My name is Jane Smith.
text_sent_to_ai: The air conditioning only blows warm air, even on the coldest setting. My name is [REDACTED_NAME].
AI systems: ['CLIMATE_CONTROL'] | summary: Customer reports that the air conditioning blows warm air instead of cold, even on the lowest temperature setting.

## Staff decisions
urgent  -> EDITED (downgrade to routine, 60 min):
{'decision': 'EDITED', 'original_route': 'URGENT_MANUAL_REVIEW', 'final_route': 'ROUTINE_DIAGNOSTIC', 'route_changed': True, 'slot_changed': True}
routine -> APPROVED:
{'decision': 'APPROVED', 'original_route': 'ROUTINE_DIAGNOSTIC', 'final_route': 'ROUTINE_DIAGNOSTIC', 'route_changed': False}
vague   -> REJECTED (not enough information):
{'decision': 'REJECTED', 'original_route': 'MORE_INFORMATION_NEEDED', 'rejection_reason': 'NOT_ENOUGH_INFORMATION'}
second decision on the routine case:
409
queue after decisions:
[]

## Server output (complete JSON log lines; uvicorn start/stop lines omitted)
{"ai_used": false, "description_chars": 82, "event": "intake", "latency_ms": 0, "model_id": null, "prompt_version": null, "reason_codes": ["SAFETY_BRAKING_IMPAIRMENT"], "redaction_types": ["PHONE"], "request_id": "<ref-1-urgent>", "route": "URGENT_MANUAL_REVIEW", "ts": "2026-12-28T17:34:44.859+00:00"}
{"ai_used": true, "description_chars": 93, "event": "intake", "latency_ms": 3460, "model_id": "gemini-3.5-flash-lite", "prompt_version": "extraction-v2", "reason_codes": ["SUPPORTED_SYSTEM_IDENTIFIED"], "redaction_types": ["NAME"], "request_id": "<ref-2-routine>", "route": "ROUTINE_DIAGNOSTIC", "ts": "2026-12-28T17:34:48.385+00:00"}
{"ai_used": true, "description_chars": 54, "event": "intake", "latency_ms": 5703, "model_id": "gemini-3.5-flash-lite", "prompt_version": "extraction-v2", "reason_codes": ["AMBIGUOUS_DESCRIPTION", "NO_SUPPORTED_SYSTEM"], "redaction_types": [], "request_id": "<ref-3-vague>", "route": "MORE_INFORMATION_NEEDED", "ts": "2026-12-28T17:34:54.163+00:00"}
{"decision": "EDITED", "event": "review", "final_route": "ROUTINE_DIAGNOSTIC", "original_route": "URGENT_MANUAL_REVIEW", "rejection_reason": null, "request_id": "<ref-1-urgent>", "resource_changed": false, "review_id": "<review-id>", "route_changed": true, "slot_changed": true, "systems_corrected": false, "ts": "2026-12-28T17:34:54.926+00:00"}
{"decision": "APPROVED", "event": "review", "final_route": "ROUTINE_DIAGNOSTIC", "original_route": "ROUTINE_DIAGNOSTIC", "rejection_reason": null, "request_id": "<ref-2-routine>", "resource_changed": false, "review_id": "<review-id>", "route_changed": false, "slot_changed": false, "systems_corrected": false, "ts": "2026-12-28T17:34:55.049+00:00"}
{"decision": "REJECTED", "event": "review", "final_route": "MORE_INFORMATION_NEEDED", "original_route": "MORE_INFORMATION_NEEDED", "rejection_reason": "NOT_ENOUGH_INFORMATION", "request_id": "<ref-3-vague>", "resource_changed": false, "review_id": "<review-id>", "route_changed": false, "slot_changed": false, "systems_corrected": false, "ts": "2026-12-28T17:34:55.175+00:00"}
{"errors": [], "event": "request_rejected", "path": "/staff/cases/{reference}/review", "status": 409, "ts": "2026-12-28T17:34:55.298+00:00"}

## Stored decision records (data/reviews.jsonl equivalent)
{"ai_used": false, "corrected_systems": null, "decision": "EDITED", "final_route": "ROUTINE_DIAGNOSTIC", "model_id": null, "original_reason_codes": ["SAFETY_BRAKING_IMPAIRMENT"], "original_route": "URGENT_MANUAL_REVIEW", "rejection_reason": null, "request_id": "<ref-1-urgent>", "resource_changed": false, "review_id": "<review-id>", "route_changed": true, "slot_changed": true, "systems_corrected": false, "ts": "2026-12-28T17:34:54+00:00"}
{"ai_used": true, "corrected_systems": null, "decision": "APPROVED", "final_route": "ROUTINE_DIAGNOSTIC", "model_id": "gemini-3.5-flash-lite", "original_reason_codes": ["SUPPORTED_SYSTEM_IDENTIFIED"], "original_route": "ROUTINE_DIAGNOSTIC", "rejection_reason": null, "request_id": "<ref-2-routine>", "resource_changed": false, "review_id": "<review-id>", "route_changed": false, "slot_changed": false, "systems_corrected": false, "ts": "2026-12-28T17:34:55+00:00"}
{"ai_used": true, "corrected_systems": null, "decision": "REJECTED", "final_route": "MORE_INFORMATION_NEEDED", "model_id": "gemini-3.5-flash-lite", "original_reason_codes": ["AMBIGUOUS_DESCRIPTION", "NO_SUPPORTED_SYSTEM"], "original_route": "MORE_INFORMATION_NEEDED", "rejection_reason": "NOT_ENOUGH_INFORMATION", "request_id": "<ref-3-vague>", "resource_changed": false, "review_id": "<review-id>", "route_changed": false, "slot_changed": false, "systems_corrected": false, "ts": "2026-12-28T17:34:55+00:00"}

## Checks
- Customer responses contain only reference, status, message and a general safety notice:
  no route, no AI output, no indication of whether AI was used.
- Queue order: urgent, more-information, routine (routine was received before the vague case).
- Staff see the original description; the model received the name replaced by `[REDACTED_NAME]`.
- Second decision on the same case: HTTP 409. Queue empty after all decisions (case text deleted).
- `grep -cE 'Jane|07700|spongy|warm air'`: 0 matches in the decision records, 0 matches in the server log.

## Limitations
One run, three hand-written synthetic cases: this demonstrates that the workflow functions
end to end, not routing accuracy (measured separately in the evaluation, #18/#19).
The staff page has no authentication (PoC, local only; see D-019).
