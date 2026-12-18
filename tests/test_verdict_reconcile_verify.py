#!/usr/bin/env python3
"""verdict 对账与失败分化骨架 · 纯 stdlib 自检。

行 verdict 与 manifest 期望对账：陌生 id、词表外期望、翻转 verdict 逐一点名；
对接在位 `verdict_reconcile.py`/`answer_schema.py`。用法:
  python verify_verdict_reconcile_verify.py [--cases vectors/verdict-reconcile-verify-cases.json]
退出码: 0 全部一致；2 存在不一致。external_run=false。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

SCHEMA = "uibc-verdict-reconcile-verify-report/1"
ALLOWED = {"PASS", "FAIL", "INCONCLUSIVE"}


def adjudicate(case: dict):
    cases = {str(c.get("id")): c for c in case["manifest"]}
    issues: list[str] = []

    for cid, c in cases.items():
        expected = c.get("expected_result")
        if expected not in ALLOWED:
            issues.append("bad_expected")

    for row in case["rows"]:
        rid = str(row.get("id", ""))
        if not rid or rid not in cases:
            issues.append("stranger_id")
            continue
        expected = cases[rid].get("expected_result")
        if row.get("verdict") not in ALLOWED:
            issues.append("row_out_of_vocab")
            continue
        if expected not in ALLOWED:
            continue
        if row["verdict"] != expected:
            issues.append("verdict_mismatch")

    issues = sorted(set(issues))
    if "verdict_mismatch" in issues:
        status = "MISMATCH"
    elif "stranger_id" in issues:
        status = "STRANGER"
    elif "bad_expected" in issues:
        status = "BAD_EXPECT"
    elif "row_out_of_vocab" in issues:
        status = "ROW_VOCAB"
    else:
        status = "MATCH"
    return status, issues


def run(cases_path: str, now: _dt.datetime) -> dict:
    with open(cases_path, encoding="utf-8") as fh:
        bundle = json.load(fh)

    rejected, agreed = [], 0
    for case in bundle["cases"]:
        status, issues = adjudicate(case)
        mismatches = []
        if status != case["expect_status"]:
            mismatches.append("status exp %s got %s" % (case["expect_status"], status))
        if issues != sorted(case["expect_issues"]):
            mismatches.append("issues exp %s got %s" % (sorted(case["expect_issues"]), issues))
        if mismatches:
            rejected.append({"id": case["id"], "mismatches": mismatches,
                             "status": status, "issues": issues})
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
    parser = argparse.ArgumentParser(description="Verdict reconcile skeleton local self-check")
    parser.add_argument("--cases", default=os.path.join(here, "vectors", "verdict-reconcile-verify-cases.json"))
    args = parser.parse_args(argv)
    now = _dt.datetime.now(_dt.timezone.utc)
    report = run(args.cases, now)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
