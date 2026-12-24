#!/usr/bin/env python3
"""Arm-level fixtures for the verdict-record rules that had none.

Scope, stated honestly: each case here implements the *decision* the rule names — a small
function from a synthetic record to an outcome — and runs it twice: once as the rule is
written (`conforming`) and once with the rule silenced (`variant`). The fixture passes only
when the two arms land on different outcomes. This is the same shape as a mutant that the
rule's own class must kill.

What this is not: an end-to-end run of the package. It does not carry a signature, it does
not read an external artefact, and it does not show that any implementation outside this
tree agrees. Those are separate claims, tracked as gaps in docs/rule-fixtures.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

VERSION = "uibc-verdict-record-fixtures-v0"

ABSENCE_CODES = ("no_verifier_available", "verifier_crashed", "input_not_fetched",
                 "requirement_not_applicable", "checked_and_failed")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def case_layers():
    """R1: layers are separate. A digest taken over the transport bytes is not a digest of
    the consumed bytes, and a record that does not say which layer it digested cannot be
    evaluated."""
    consumed = b"payload: 41\n"
    as_received = b"content-type: text/plain\r\n" + consumed   # a header the transport added
    digest = _sha(as_received)                                  # wrong layer on purpose

    record = {"bytes_sha256": digest, "layer": None}

    def conforming(rec):
        if not rec.get("layer"):
            return "NOT_EVALUABLE"          # R1: an unnamed layer is not a layer
        return "MATCH" if rec["layer"] == "consumed" and rec["bytes_sha256"] == _sha(consumed) else "MISMATCH"

    def variant(rec):
        return "MATCH" if rec["bytes_sha256"] == digest else "MISMATCH"   # any layer will do

    named_wrongly = {"bytes_sha256": digest, "layer": "consumed"}
    rows = [
        {"arm": "conforming (layer unnamed)", "outcome": conforming(record)},
        {"arm": "conforming (layer named, wrong bytes)", "outcome": conforming(named_wrongly)},
        {"arm": "variant (layer ignored)", "outcome": variant(named_wrongly)},
    ]
    ok = rows[0]["outcome"] == "NOT_EVALUABLE" and rows[1]["outcome"] == "MISMATCH" \
        and rows[2]["outcome"] == "MATCH" and rows[1]["outcome"] != rows[2]["outcome"]
    return _case("R1 layers are separate", "unnamed layer is NOT_EVALUABLE; a digest over the transport bytes is not a match", rows, ok)


def case_consumed_bytes():
    """R2: digests are over consumed bytes. A verifier that normalises before hashing
    accepts bytes the producer never consumed — and cannot tell a rewrite from a match."""
    consumed = b"line one\nline two\n"
    rewritten = b"line one\r\nline two\r\n"          # a middlebox that decided to be helpful
    digest = _sha(consumed)

    def conforming(raw):
        return "MATCH" if _sha(raw) == digest else "MISMATCH"

    def variant(raw):
        return "MATCH" if _sha(raw.replace(b"\r\n", b"\n")) == digest else "MISMATCH"

    rows = [
        {"arm": "conforming (bytes as consumed)", "outcome": conforming(consumed)},
        {"arm": "conforming (bytes rewritten in transit)", "outcome": conforming(rewritten)},
        {"arm": "variant (normalise, then hash)", "outcome": variant(rewritten)},
    ]
    ok = rows[0]["outcome"] == "MATCH" and rows[1]["outcome"] == "MISMATCH" \
        and rows[2]["outcome"] == "MATCH" and rows[1]["outcome"] != rows[2]["outcome"]
    return _case("R2 digests are over consumed bytes",
                 "a transport rewrite must not become a match; normalising cannot see the difference", rows, ok)


def case_absence_labelled():
    """R3: absence is labelled. An absence with no code, or with a code outside the closed
    set, is not an absence — it is a silence."""
    def conforming(rec):
        code = rec.get("reason_code")
        if code is None:
            return "NOT_EVALUABLE (no_reason_code)"
        if code not in ABSENCE_CODES:
            return "NOT_EVALUABLE (code_not_in_closed_set)"
        return "ABSENT"

    def variant(rec):
        return "ABSENT"                      # any silence counts as absence

    rows = [
        {"arm": "conforming (no code)", "outcome": conforming({})},
        {"arm": "conforming (invented code)", "outcome": conforming({"reason_code": "not_checked_yet"})},
        {"arm": "conforming (closed-set code)", "outcome": conforming({"reason_code": "verifier_crashed"})},
        {"arm": "variant (any silence is absence)", "outcome": variant({})},
    ]
    ok = rows[0]["outcome"].startswith("NOT_EVALUABLE") and rows[1]["outcome"].startswith("NOT_EVALUABLE") \
        and rows[2]["outcome"] == "ABSENT" and rows[3]["outcome"] == "ABSENT" \
        and rows[0]["outcome"] != rows[3]["outcome"]
    return _case("R3 absence is labelled",
                 "absent needs a closed-set code; two different refusals, one for a missing code and one for a code outside the set",
                 rows, ok)


def case_measured_pass():
    """R4: a pass needs a measured pass. Only observations that actually ran can carry a
    pass; `verifier_absent` is not one of them."""
    RECORD = {"observations": [{"kind": "verifier_absent", "detail": "no tool on this host"}],
              "_pass": False}

    def conforming(rec):
        ran = [o for o in rec["observations"] if o["kind"] == "measured"]
        if not ran:
            return "NOT_EVALUABLE (nothing measured)"
        return "PASS" if all(o.get("result") == "pass" for o in ran) else "FAIL"

    def variant(rec):
        return "PASS"                        # no failures seen, so it passed

    rows = [
        {"arm": "conforming (only verifier_absent)", "outcome": conforming(RECORD)},
        {"arm": "conforming (measured pass)", "outcome": conforming({"observations": [{"kind": "measured", "result": "pass"}]})},
        {"arm": "variant (no failure is a pass)", "outcome": variant(RECORD)},
    ]
    ok = rows[0]["outcome"].startswith("NOT_EVALUABLE") and rows[1]["outcome"] == "PASS" \
        and rows[2]["outcome"] == "PASS" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("R4 pass needs a measured pass",
                 "an unmeasured record is NOT_EVALUABLE, not a pass", rows, ok)


def case_disagreement_outranks():
    """R5: disagreement outranks agreement. Two observations of the same object that
    disagree cannot be reduced to the later or the friendlier one."""
    # Order matters to the mutant, not to the rule: put the fail first so "last observation
    # wins" answers pass while the rule answers fail. A mutant that happens to agree with the
    # rule on this input would prove nothing.
    rec = {"observations": [{"by": "verifier-a", "result": "fail"},
                            {"by": "verifier-b", "result": "pass"}]}

    def conforming(r):
        results = {o["result"] for o in r["observations"]}
        if len(results) > 1:
            return "FAIL (disagreement)"
        return "PASS" if results == {"pass"} else "FAIL"

    def variant(r):
        return r["observations"][-1]["result"].upper()   # last writer wins

    rows = [
        {"arm": "conforming (one pass, one fail)", "outcome": conforming(rec)},
        {"arm": "conforming (both pass)", "outcome": conforming({"observations": [{"result": "pass"}, {"result": "pass"}]})},
        {"arm": "variant (last observation wins)", "outcome": variant(rec)},
    ]
    ok = rows[0]["outcome"].startswith("FAIL") and rows[1]["outcome"] == "PASS" \
        and rows[2]["outcome"] == "PASS" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("R5 disagreement outranks agreement",
                 "one pass and one fail is a fail, not the later observation", rows, ok)


def case_negative_control_executed():
    """R7: negative controls are executed, not asserted. A control cited without its own
    bytes has not run here."""
    def conforming(rec):
        ctl = rec.get("negative_control")
        if not ctl:
            return "NOT_EVALUABLE (no control cited)"
        if not ctl.get("bytes_sha256"):
            return "NOT_EVALUABLE (control asserted, not executed)"
        return "CONTROL_EXECUTED"

    def variant(rec):
        return "CONTROL_EXECUTED" if rec.get("negative_control") else "NOT_EVALUABLE (no control cited)"

    rows = [
        {"arm": "conforming (control in prose only)", "outcome": conforming({"negative_control": {"text": "we also tried a bad one"}})},
        {"arm": "conforming (control with bytes)", "outcome": conforming({"negative_control": {"bytes_sha256": _sha(b"bad input")}})},
        {"arm": "variant (citation counts)", "outcome": variant({"negative_control": {"text": "we also tried a bad one"}})},
    ]
    ok = rows[0]["outcome"].startswith("NOT_EVALUABLE") and rows[1]["outcome"] == "CONTROL_EXECUTED" \
        and rows[2]["outcome"] == "CONTROL_EXECUTED" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("R7 negative controls are executed",
                 "a control with no bytes has not run", rows, ok)


def case_reevaluation_expressed():
    """R8: re-evaluation is expressed, not inherited. A second record under a new policy must
    say what it re-decided; a reader must not be left holding an old verdict."""
    first = {"id": "record-1", "policy": "policy-a", "verdict": "PASS", "reevaluates": None}
    second_ok = {"policy": "policy-b", "verdict": "FAIL", "reevaluates": "record-1"}
    second_silent = {"policy": "policy-b", "verdict": "FAIL", "reevaluates": None}

    def conforming(recs):
        seen = set()
        for i, r in enumerate(recs):
            if r["reevaluates"] and r["reevaluates"] not in seen:
                return "NOT_EVALUABLE (re-evaluates an unseen record)"
            if i > 0 and not r["reevaluates"]:
                return "NOT_EVALUABLE (second record inherits silently)"
            seen.add(r.get("id", "record-%d" % i))
        return "RE-EVALUATED"

    def variant(recs):
        return "RE-EVALUATED"

    rows = [
        {"arm": "conforming (second record declares what it re-decides)", "outcome": conforming([first, second_ok])},
        {"arm": "conforming (second record silent)", "outcome": conforming([first, second_silent])},
        {"arm": "variant (any second record counts)", "outcome": variant([first, second_silent])},
    ]
    ok = rows[0]["outcome"] == "RE-EVALUATED" and rows[1]["outcome"].startswith("NOT_EVALUABLE") \
        and rows[2]["outcome"] == "RE-EVALUATED" and rows[1]["outcome"] != rows[2]["outcome"]
    return _case("R8 re-evaluation is expressed",
                 "a silent second record is not a re-evaluation", rows, ok)


def _case(name, required, rows, ok):
    return {"case": name, "required": required, "rows": rows, "ok": bool(ok)}


CASES = [case_layers, case_consumed_bytes, case_absence_labelled, case_measured_pass,
         case_disagreement_outranks, case_negative_control_executed, case_reevaluation_expressed]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    results = [c() for c in CASES]
    doc = {"version": VERSION, "results": results, "ok": all(r["ok"] for r in results)}
    if a.json:
        print(json.dumps(doc, ensure_ascii=False, indent=1))
    else:
        for r in results:
            print(r["case"])
            print("  required:", r["required"])
            for row in r["rows"]:
                print("  %-52s -> %s" % (row["arm"], row["outcome"]))
            print("  %s" % ("PASS" if r["ok"] else "FAIL: arms agree, so this fixture measures nothing"))
        print()
        print("VERDICT:", "%d rules, %d fixtures, each able to tell the rule from its absence"
              % (len(results), len(results)) if doc["ok"]
              else "at least one fixture cannot distinguish, which is a FAIL")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
