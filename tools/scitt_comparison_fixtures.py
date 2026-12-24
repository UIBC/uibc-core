#!/usr/bin/env python3
"""Arm-level fixtures for R1-R4 of the state-comparison draft (R5 lives with the encoding
fixtures, since it is about naming an encoding).

Contract is the same as the other fixture tools: each case is a small decision function
taken from the rule as written, run as written (`conforming`) and with the rule silenced
(`variant`); PASS means the two arms disagree, i.e. the rule does work.

Scope, stated honestly: decision-function level over synthetic comparison records, one
implementation, same tree as the rules. Not an end-to-end run, not an independent one.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

VERSION = "uibc-scitt-comparison-fixtures-v0"


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _case(name, required, rows, ok):
    return {"case": name, "required": required, "rows": rows, "ok": bool(ok)}


def r1_structural():
    """R1: a comparison record names the compared state, the comparison target and the
    result. A record missing one of them has not compared anything."""
    def conforming(rec):
        missing = [k for k in ("compared_state", "target", "result") if k not in rec or rec[k] is None]
        if missing:
            return "not_evaluated (missing %s)" % ",".join(missing)
        return rec["result"]

    def variant(rec):
        return rec.get("result") or "not_evaluated (no result)"

    rec = {"compared_state": "s-1", "target": None, "result": "verified"}
    rows = [
        {"arm": "conforming (target unnamed)", "outcome": conforming(rec)},
        {"arm": "conforming (all three named)", "outcome": conforming({"compared_state": "s-1", "target": "t-1", "result": "verified"})},
        {"arm": "variant (result is enough)", "outcome": variant(rec)},
    ]
    ok = rows[0]["outcome"].startswith("not_evaluated") and rows[1]["outcome"] == "verified" \
        and rows[2]["outcome"] == "verified" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("R1 structural requirement", "compared state, target and result are all required", rows, ok)


def r2_freshness():
    """R2: a comparison is only good within its freshness bound. Past the bound the honest
    outcome is unresolved, not verified."""
    def conforming(rec):
        if rec["age_s"] > rec["max_age_s"]:
            return "unresolved (stale)"
        return "verified"

    def variant(rec):
        return "verified"

    rec = {"age_s": 900, "max_age_s": 300}
    rows = [
        {"arm": "conforming (past the bound)", "outcome": conforming(rec)},
        {"arm": "conforming (inside the bound)", "outcome": conforming({"age_s": 10, "max_age_s": 300})},
        {"arm": "variant (freshness ignored)", "outcome": variant(rec)},
    ]
    ok = rows[0]["outcome"].startswith("unresolved") and rows[1]["outcome"] == "verified" \
        and rows[2]["outcome"] == "verified" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("R2 freshness", "past the bound is unresolved, not verified", rows, ok)


def r3_movement_and_verdict():
    """R3: if the state moved after the comparison, an allow verdict cannot be inherited;
    the comparison must be re-run and the record must say so."""
    def conforming(rec):
        if rec["moved_after_comparison"]:
            return "unresolved (state moved; verdict not carried forward)"
        return rec["result"]

    def variant(rec):
        return rec["result"]

    rec = {"moved_after_comparison": True, "result": "verified"}
    rows = [
        {"arm": "conforming (moved after comparison)", "outcome": conforming(rec)},
        {"arm": "conforming (did not move)", "outcome": conforming({"moved_after_comparison": False, "result": "verified"})},
        {"arm": "variant (verdict carried forward)", "outcome": variant(rec)},
    ]
    ok = rows[0]["outcome"].startswith("unresolved") and rows[1]["outcome"] == "verified" \
        and rows[2]["outcome"] == "verified" and rows[0]["outcome"] != rows[2]["outcome"]
    return _case("R3 movement and verdict", "a moved state cannot keep an allow verdict", rows, ok)


def r4_equality():
    """R4: equality is same bytes under the same declared encoding against the same target.
    Equal digests about different targets are not equality of state."""
    a = b"state-v1\r\nend\r\n"
    b = b"state-v1\r\nend\r\n"
    other_target = b"other-state\r\n"

    def conforming(x, y, tx, ty, declared):
        if not declared:
            return "not_evaluated (encoding unnamed)"
        if tx != ty:
            return "not_evaluated (different targets)"
        return "equal" if x == y else "different"

    def variant(x, y, tx, ty, declared):
        return "equal" if _sha(x) == _sha(y) else "different"

    rows = [
        {"arm": "conforming (same bytes, same target)", "outcome": conforming(a, b, "t-1", "t-1", "utf8-crlf")},
        {"arm": "conforming (same bytes, different target)", "outcome": conforming(a, b, "t-1", "t-2", "utf8-crlf")},
        {"arm": "conforming (encoding unnamed)", "outcome": conforming(a, other_target, "t-1", "t-1", None)},
        {"arm": "variant (digest comparison only)", "outcome": variant(a, b, "t-1", "t-2", "utf8-crlf")},
    ]
    ok = rows[0]["outcome"] == "equal" and rows[1]["outcome"].startswith("not_evaluated") \
        and rows[2]["outcome"].startswith("not_evaluated") and rows[3]["outcome"] == "equal" \
        and rows[1]["outcome"] != rows[3]["outcome"]
    return _case("R4 equality", "equality of state needs same target and a named encoding", rows, ok)


CASES = [r1_structural, r2_freshness, r3_movement_and_verdict, r4_equality]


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
                print("  %-46s -> %s" % (row["arm"], row["outcome"]))
            print("  %s" % ("PASS" if r["ok"] else "FAIL: arms agree, so this fixture measures nothing"))
        print()
        print("VERDICT:", "%d rules, %d fixtures, each able to tell the rule from its absence"
              % (len(results), len(results)) if doc["ok"]
              else "at least one fixture cannot distinguish, which is a FAIL")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
