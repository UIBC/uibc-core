#!/usr/bin/env python3
"""Arm-level fixtures for P1-P8 of the point-in-time draft.

Same contract as tools/verdict_record_fixtures.py: each case is a small decision function
taken from the rule as written, run twice — as written (`conforming`) and with the rule
silenced (`variant`). PASS means the two arms land on different outcomes, i.e. the rule is
doing work rather than decorating the prose.

Scope, stated honestly: decision-function level over synthetic objects, one implementation,
in the same tree as the rules. It is not an end-to-end run and it is not an independent
implementation.
"""
from __future__ import annotations

import argparse
import json
import sys

VERSION = "uibc-point-in-time-fixtures-v0"

OUTCOMES = ("PRESENT_AT_T", "ABSENT_AT_T", "HELD_BY", "NOT_EVALUABLE")


def _case(name, required, rows, ok):
    return {"case": name, "required": required, "rows": rows, "ok": bool(ok)}


def p1_separate_inputs():
    """P1: the anchor, the signed head and the cosignature are three inputs. A record that
    cites one of them and calls it all three has not distinguished them."""
    def conforming(rec):
        missing = [k for k in ("anchor", "head", "cosignature") if not rec.get(k)]
        return "NOT_EVALUABLE (missing %s)" % ",".join(missing) if missing else "EVALUABLE"

    def variant(rec):
        return "EVALUABLE" if rec.get("head") else "NOT_EVALUABLE (missing head)"

    rec = {"head": "h", "anchor": None, "cosignature": None}
    rows = [
        {"arm": "conforming (head only)", "outcome": conforming(rec)},
        {"arm": "conforming (all three)", "outcome": conforming({"head": "h", "anchor": "a", "cosignature": "c"})},
        {"arm": "variant (head is enough)", "outcome": variant(rec)},
    ]
    ok = rows[0]["outcome"].startswith("NOT_EVALUABLE") and rows[1]["outcome"] == "EVALUABLE" \
        and rows[2]["outcome"] == "EVALUABLE" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("P1 separate the anchor, the signed head and the cosignature",
                 "one input cannot stand for three", rows, ok)


def p2_consistency_is_not_authentication():
    """P2: a consistency proof says the head extends the anchor; it does not say who signed
    the head. Without a cosignature the outcome is an answer about the wrong thing."""
    def conforming(rec):
        if not rec.get("cosignature_valid"):
            return "NOT_EVALUABLE (consistency proof does not authenticate the head)"
        return "PRESENT_AT_T" if rec.get("entry_in_head") else "ABSENT_AT_T"

    def variant(rec):
        return "PRESENT_AT_T" if rec.get("entry_in_head") else "ABSENT_AT_T"

    rec = {"consistency_proof": True, "cosignature_valid": False, "entry_in_head": True}
    rows = [
        {"arm": "conforming (proof, no cosignature)", "outcome": conforming(rec)},
        {"arm": "conforming (proof and cosignature)", "outcome": conforming({"cosignature_valid": True, "entry_in_head": True})},
        {"arm": "variant (proof is enough)", "outcome": variant(rec)},
    ]
    ok = rows[0]["outcome"].startswith("NOT_EVALUABLE") and rows[1]["outcome"] == "PRESENT_AT_T" \
        and rows[2]["outcome"] == "PRESENT_AT_T" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("P2 a consistency proof does not authenticate a head",
                 "no cosignature means NOT_EVALUABLE, not an answer", rows, ok)


def p3_absence_needs_complete_set():
    """P3: absence is only assertable over a complete entry set. Over a partial set the
    honest outcome is not ABSENT_AT_T."""
    def conforming(rec):
        if not rec.get("complete"):
            return "NOT_EVALUABLE (entry set incomplete)"
        return "ABSENT_AT_T" if not rec.get("entry_present") else "PRESENT_AT_T"

    def variant(rec):
        return "ABSENT_AT_T" if not rec.get("entry_present") else "PRESENT_AT_T"

    rec = {"complete": False, "entry_present": False}
    rows = [
        {"arm": "conforming (partial set, entry missing)", "outcome": conforming(rec)},
        {"arm": "conforming (complete set, entry missing)", "outcome": conforming({"complete": True, "entry_present": False})},
        {"arm": "variant (partial set is enough)", "outcome": variant(rec)},
    ]
    ok = rows[0]["outcome"].startswith("NOT_EVALUABLE") and rows[1]["outcome"] == "ABSENT_AT_T" \
        and rows[2]["outcome"] == "ABSENT_AT_T" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("P3 absence requires a complete entry set",
                 "partial set cannot yield ABSENT_AT_T", rows, ok)


def p4_upper_bound_is_own_outcome():
    """P4: asking about a T before the earliest anchor is HELD_BY — the log cannot answer,
    which is neither present nor absent."""
    def conforming(rec):
        if rec["t"] < rec["earliest_anchor"]:
            return "HELD_BY"
        return "PRESENT_AT_T" if rec.get("entry_present") else "ABSENT_AT_T"

    def variant(rec):
        return "PRESENT_AT_T" if rec.get("entry_present") else "ABSENT_AT_T"

    rec = {"t": 5, "earliest_anchor": 9, "entry_present": True}
    rows = [
        {"arm": "conforming (T before earliest anchor)", "outcome": conforming(rec)},
        {"arm": "conforming (T after anchor)", "outcome": conforming({"t": 10, "earliest_anchor": 9, "entry_present": True})},
        {"arm": "variant (answer anyway)", "outcome": variant(rec)},
    ]
    ok = rows[0]["outcome"] == "HELD_BY" and rows[1]["outcome"] == "PRESENT_AT_T" \
        and rows[2]["outcome"] == "PRESENT_AT_T" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("P4 the upper bound is its own outcome", "before the anchor is HELD_BY, not PRESENT/ABSENT", rows, ok)


def p5_missing_inputs_first():
    """P5: missing inputs precede every other consideration. A record that is missing an
    input must not be reported under a verdict that implies the inputs were all there."""
    def conforming(rec):
        missing = [k for k, v in rec.items() if k.startswith("has_") and not v]
        if missing:
            return "NOT_EVALUABLE (missing %s)" % ",".join(missing)
        return "FAIL" if rec.get("mismatch") else "PASS"

    def variant(rec):
        return "FAIL" if rec.get("mismatch") else "PASS"

    rec = {"has_anchor": True, "has_head": False, "mismatch": True}
    rows = [
        {"arm": "conforming (input missing, also mismatch)", "outcome": conforming(rec)},
        {"arm": "conforming (all inputs, mismatch)", "outcome": conforming({"has_anchor": True, "has_head": True, "mismatch": True})},
        {"arm": "variant (verdict first)", "outcome": variant(rec)},
    ]
    ok = rows[0]["outcome"].startswith("NOT_EVALUABLE") and rows[1]["outcome"] == "FAIL" \
        and rows[2]["outcome"] == "FAIL" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("P5 missing inputs precede all other considerations",
                 "NOT_EVALUABLE outranks FAIL when an input is missing", rows, ok)


def p6_fold_is_a_required_control():
    """P6: the fold is a required negative control. A reconstruction that accepts more than
    one encoding of the same promise has no control, so it cannot claim to have folded."""
    def conforming(fold):
        return "FOLDED" if fold["accepted_forms"] == 1 and fold["control_executed"] else \
            "NOT_EVALUABLE (no control: %d form(s) accepted)" % fold["accepted_forms"]

    def variant(fold):
        return "FOLDED" if fold["accepted_forms"] >= 1 else "NOT_EVALUABLE (nothing accepted)"

    fold = {"accepted_forms": 2, "control_executed": True}
    rows = [
        {"arm": "conforming (two forms accepted)", "outcome": conforming(fold)},
        {"arm": "conforming (one form, control run)", "outcome": conforming({"accepted_forms": 1, "control_executed": True})},
        {"arm": "variant (any accepted form is a fold)", "outcome": variant(fold)},
    ]
    ok = rows[0]["outcome"].startswith("NOT_EVALUABLE") and rows[1]["outcome"] == "FOLDED" \
        and rows[2]["outcome"] == "FOLDED" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("P6 the fold is a required negative control", "more than one accepted encoding kills the fold", rows, ok)


def p7_equal_length_is_not_equal_content():
    """P7: equal length is not equal content. Two states of the same size that differ in
    bytes are different states, and a digest comparison must be over the bytes."""
    a, b = b"line1\r\nline2\r\n", b"line1\nline2\n\n\n"

    def conforming(x, y):
        return "SAME" if x == y else "DIFFERENT"

    def variant(x, y):
        return "SAME" if len(x) == len(y) else "DIFFERENT"

    rows = [
        {"arm": "conforming (equal length, different bytes)", "outcome": conforming(a, b)},
        {"arm": "conforming (identical)", "outcome": conforming(a, a)},
        {"arm": "variant (length is identity)", "outcome": variant(a, b)},
    ]
    ok = len(a) == len(b) and rows[0]["outcome"] == "DIFFERENT" and rows[1]["outcome"] == "SAME" \
        and rows[2]["outcome"] == "SAME" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("P7 equal length is not equal content", "14 bytes each, different digests", rows, ok)


def p8_outcome_belongs_to_an_evaluation():
    """P8: the outcome is a property of an evaluation, not of the entry. The same entry under
    two anchors can answer differently, so an entry-level verdict is not reusable."""
    entry = {"id": "e-1", "present_from": 10}

    def conforming(t, anchor):
        if t < anchor:
            return "HELD_BY"
        return "PRESENT_AT_T" if t >= entry["present_from"] else "ABSENT_AT_T"

    def variant(t, anchor):
        return "PRESENT" if entry["present_from"] <= 99 else "ABSENT"   # entry-level, time-blind

    rows = [
        {"arm": "conforming (T=5, anchor=9)", "outcome": conforming(5, 9)},
        {"arm": "conforming (T=5, anchor=1)", "outcome": conforming(5, 1)},
        {"arm": "variant (entry carries one verdict)", "outcome": variant(5, 9)},
    ]
    ok = rows[0]["outcome"] == "HELD_BY" and rows[1]["outcome"] == "ABSENT_AT_T" \
        and rows[0]["outcome"] != rows[1]["outcome"] and rows[2]["outcome"] not in ("HELD_BY", "ABSENT_AT_T")
    return _case("P8 the outcome is a property of an evaluation",
                 "the same entry answers differently under two anchors", rows, ok)


CASES = [p1_separate_inputs, p2_consistency_is_not_authentication, p3_absence_needs_complete_set,
         p4_upper_bound_is_own_outcome, p5_missing_inputs_first, p6_fold_is_a_required_control,
         p7_equal_length_is_not_equal_content, p8_outcome_belongs_to_an_evaluation]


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
                print("  %-50s -> %s" % (row["arm"], row["outcome"]))
            print("  %s" % ("PASS" if r["ok"] else "FAIL: arms agree, so this fixture measures nothing"))
        print()
        print("VERDICT:", "%d rules, %d fixtures, each able to tell the rule from its absence"
              % (len(results), len(results)) if doc["ok"]
              else "at least one fixture cannot distinguish, which is a FAIL")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
