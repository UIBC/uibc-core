#!/usr/bin/env python3
"""诊断 note 对账骨架 · 纯 stdlib 自检。

note 由 verdict、期望码、reported 码重算；干净行留空，否则三类诊断之一。
对接在位 `row_note_reconcile.py`。用法:
  python verify_row_note_reconcile_verify.py [--cases vectors/row-note-reconcile-verify-cases.json]
退出码: 0 全部一致；2 存在不一致。external_run=false。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

SCHEMA = "uibc-row-note-reconcile-verify-report/1"
REFUSED = {"FAIL", "INCONCLUSIVE"}
NOTE_ACCEPTED_REFUSED = "refused a package that is correct"
NOTE_REFUSED_UNNAMED = "refused but did not name an expected check"
NOTE_NOT_REFUSED = "did not refuse a package that is broken"


def expected_note(row: dict, expected: list[str]) -> str:
    reported = set(row.get("reported") or [])
    if not expected:
        ok = row.get("verdict") != "FAIL" and not reported
        return "" if ok else NOTE_ACCEPTED_REFUSED
    refused = row.get("verdict") in REFUSED
    named = bool(reported & set(expected))
    if refused and named:
        return ""
    if refused:
        return NOTE_REFUSED_UNNAMED
    return NOTE_NOT_REFUSED


def adjudicate(case: dict):
    cases = {str(c["id"]): (c.get("expected_checks") or []) for c in case["manifest"]}
    problems: list[str] = []

    for row in case["rows"]:
        rid = str(row.get("id", ""))
        if not rid or rid not in cases:
            problems.append("stranger")
            continue
        if not isinstance(row.get("note"), str):
            problems.append("non_string")
            continue
        if row["note"] != expected_note(row, cases[rid]):
            problems.append("mismatch")

    problems = sorted(set(problems))
    return ("FAIL" if problems else "PASS"), problems


def run(cases_path: str, now: _dt.datetime) -> dict:
    with open(cases_path, encoding="utf-8") as fh:
        bundle = json.load(fh)

    rejected, agreed = [], 0
    for case in bundle["cases"]:
        verdict, problems = adjudicate(case)
        mismatches = []
        if verdict != case["expect_verdict"]:
            mismatches.append("verdict exp %s got %s" % (case["expect_verdict"], verdict))
        if problems != sorted(case["expect_problems"]):
            mismatches.append("problems exp %s got %s" % (sorted(case["expect_problems"]), problems))
        if mismatches:
            rejected.append({"id": case["id"], "mismatches": mismatches,
                             "verdict": verdict, "problems": problems})
        else:
            agreed += 1

    digest = hashlib.sha256(open(cases_path, "rb").read()).hexdigest()
    return {
        "schema": SCHEMA,
        "self_attested": True,
        "self_run": True,
        "external_run": False,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cases_file": os.path.basename(cases_path),
        "cases_sha256": digest,
        "cases_total": len(bundle["cases"]),
        "agreed": agreed,
        "rejected": rejected,
        "verdict": "PASS" if not rejected else "FAIL",
    }


def main(argv=None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Diagnostic-note reconcile skeleton local self-check")
    parser.add_argument("--cases", default=os.path.join(here, "vectors", "row-note-reconcile-verify-cases.json"))
    args = parser.parse_args(argv)
    now = _dt.datetime.now(_dt.timezone.utc)
    report = run(args.cases, now)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
