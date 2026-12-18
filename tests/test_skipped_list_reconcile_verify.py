#!/usr/bin/env python3
"""跳过清单一致性骨架 · 纯 stdlib 自检。

skipped 行 attack/reason 非空；attack 列表内唯一；不与导出 case 重名。
对接在位 `skipped_list_reconcile.py`。用法:
  python verify_skipped_list_reconcile_verify.py [--cases vectors/skipped-list-reconcile-verify-cases.json]
退出码: 0 全部一致；2 存在不一致。external_run=false。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

SCHEMA = "uibc-skipped-list-reconcile-verify-report/1"


def adjudicate(case: dict):
    case_attacks = {str(c.get("attack", "")).strip() for c in case["cases"]}
    attacks: list[str] = []
    problems: list[str] = []

    for row in case["skipped"]:
        attack = str(row.get("attack", "")).strip()
        reason = str(row.get("reason", "")).strip()
        if not attack or not reason:
            problems.append("blank")
        if attack:
            attacks.append(attack)

    duplicates = {a for a in attacks if attacks.count(a) > 1}
    if duplicates:
        problems.append("duplicates")
    overlap = set(attacks) & case_attacks
    if overlap:
        problems.append("overlap")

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
    parser = argparse.ArgumentParser(description="Skipped-list consistency skeleton local self-check")
    parser.add_argument("--cases", default=os.path.join(here, "vectors", "skipped-list-reconcile-verify-cases.json"))
    args = parser.parse_args(argv)
    now = _dt.datetime.now(_dt.timezone.utc)
    report = run(args.cases, now)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
