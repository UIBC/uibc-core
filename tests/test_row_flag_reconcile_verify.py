#!/usr/bin/env python3
"""行内 refused 标志对账骨架 · 纯 stdlib 自检。

`refused` 布尔须与 verdict 一致：FAIL→true，非 FAIL→false；非布尔与不符点名。
对接在位 `refused_flag_reconcile.py`。用法:
  python verify_row_flag_reconcile_verify.py [--cases vectors/row-flag-reconcile-verify-cases.json]
退出码: 0 全部一致；2 存在不一致。external_run=false。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

SCHEMA = "uibc-row-flag-reconcile-verify-report/1"
ALLOWED = {"PASS", "FAIL", "INCONCLUSIVE"}


def adjudicate(case: dict):
    problems: list[str] = []
    for row in case["rows"]:
        refused = row.get("refused")
        verdict = row.get("verdict")
        if not isinstance(refused, bool):
            problems.append("refused_not_boolean")
            continue
        if verdict not in ALLOWED:
            problems.append("row_out_of_vocab")
            continue
        if refused != (verdict == "FAIL"):
            problems.append("refused_mismatch")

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
    parser = argparse.ArgumentParser(description="Row-flag reconcile skeleton local self-check")
    parser.add_argument("--cases", default=os.path.join(here, "vectors", "row-flag-reconcile-verify-cases.json"))
    args = parser.parse_args(argv)
    now = _dt.datetime.now(_dt.timezone.utc)
    report = run(args.cases, now)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
