"""Verifier-side evaluation discipline (C7 / 验证器评估纪律).

Why this exists
---------------
A delegation chain is a claim about authority; the verifier turns that claim
into a decision. Chain formats standardize the claim, but the verifier half is
easily under-specified: two verifiers can check the same chain, both report
success, and enforce different policy. The evaluation discipline (WIMSE
evaluation draft) states the explicit inputs a decision depends on, how stale
or unavailable sources behave, and fail-closed rules: an unparseable entry must
not be dropped and still approved; "now" must be an independent reference, not
derived from the records being judged, or expired authority stays alive.

Evaluation record:
  * `inputs`  - `{name, source, state}`; state one of `fresh`, `stale`, `unavailable`;
  * `now_ref` - independent reference time for the decision;
  * `unparseable` - `{name, action}`; action `block` (keep blocking) or `drop`;
  * `now_from_judged` - True if "now" was derived from the judged records.

Rules:
  * a missing/unknown input source or state -> UNKNOWN/FAIL as appropriate;
  * stale/unavailable input blocks the decision (UNKNOWN, not a pass);
  * an unparseable entry that is dropped is FAIL; a blocked entry stays UNKNOWN;
  * a decision time sourced from the judged records is FAIL.

This module audits the evaluation inputs only. It does not fetch a source,
verify a signature, or run the policy engine.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = ["evaluation_report", "audit_evaluation"]

STATES = ("fresh", "stale", "unavailable")
UNPARSEABLE_ACTIONS = ("block", "drop")


def audit_evaluation(record: dict) -> list[Check]:
    checks: list[Check] = []

    if not isinstance(record, dict):
        return [Check("evaluation:shape", UNKNOWN, "evaluation record is not a record")]

    inputs = record.get("inputs")
    if not isinstance(inputs, list) or not inputs:
        checks.append(Check("evaluation:inputs", UNKNOWN, "evaluation inputs absent"))
        inputs = []

    for i, entry in enumerate(inputs):
        where = "input[%d]" % i
        if not isinstance(entry, dict):
            checks.append(Check(where, FAIL, "input must be an object"))
            continue
        if not entry.get("source"):
            checks.append(Check(where + ":source", UNKNOWN, "input source absent"))
        state = entry.get("state")
        if state not in STATES:
            checks.append(Check(where + ":state", FAIL, "unknown state %r" % (state,)))
        elif state == "fresh":
            checks.append(Check(where + ":state", PASS, ""))
        else:
            checks.append(Check(where + ":state", UNKNOWN,
                                 "source %s; decision blocked" % state))

    unparseable = record.get("unparseable") or []
    for i, entry in enumerate(unparseable):
        where = "unparseable[%d]" % i
        if not isinstance(entry, dict):
            checks.append(Check(where, FAIL, "entry must be an object"))
            continue
        action = entry.get("action")
        if action not in UNPARSEABLE_ACTIONS:
            checks.append(Check(where + ":action", FAIL, "unknown action %r" % (action,)))
        elif action == "drop":
            checks.append(Check(where + ":action", FAIL,
                                "unparseable entry dropped while approving"))
        else:
            checks.append(Check(where + ":action", UNKNOWN, "unparseable entry kept blocking"))

    now_ref = record.get("now_ref")
    if not now_ref:
        checks.append(Check("evaluation:now_ref", UNKNOWN, "independent reference time absent"))
    elif record.get("now_from_judged") is True:
        checks.append(Check("evaluation:now_ref", FAIL,
                            "decision time derived from judged records"))
    elif record.get("now_from_judged") is not False:
        checks.append(Check("evaluation:now_ref", FAIL,
                            "now_from_judged must be boolean false"))
    else:
        checks.append(Check("evaluation:now_ref", PASS, ""))

    return checks


def evaluation_report(record: dict) -> dict:
    """Plain-data report: evaluable, blocking inputs, dropped unparseable."""
    if not isinstance(record, dict):
        return {"evaluable": False, "blocking_inputs": 0, "dropped_unparseable": 0}

    inputs = record.get("inputs") if isinstance(record.get("inputs"), list) else []
    blocking = sum(1 for e in inputs if isinstance(e, dict) and e.get("state") in ("stale", "unavailable"))
    dropped = sum(1 for e in (record.get("unparseable") or [])
                  if isinstance(e, dict) and e.get("action") == "drop")

    checks = audit_evaluation(record)
    evaluable = bool(checks) and all(c.verdict == PASS for c in checks)
    return {"evaluable": bool(evaluable), "blocking_inputs": blocking,
            "dropped_unparseable": dropped}
