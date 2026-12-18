#!/usr/bin/env python3
"""证据分级 C0–C5 骨架 · 纯 stdlib 自检。

定级按在场证据而非声明；高报、VERIFIED 证据下限、否证六问缺键对接在位 `claims.py`。
用法:
  python verify_claim_grade_verify.py [--cases vectors/claim-grade-verify-cases.json]
退出码: 0 全部一致；2 存在不一致。external_run=false。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

SCHEMA = "uibc-claim-grade-verify-report/1"
GRADES = ["C0", "C1", "C2", "C3", "C4", "C5"]
FALSIFIER_KEYS = ["breaks_when", "counterexample", "reproduce", "blame_rule", "revision", "reverify"]


def _rank(grade: str) -> int:
    return GRADES.index(grade) if grade in GRADES else -1


def ceiling(evidence: dict) -> str:
    docs = evidence.get("docs") or []
    tests = evidence.get("tests") or []
    external = evidence.get("external_reproductions") or []
    impls = evidence.get("implementations") or []
    orgs = evidence.get("organisations") or []
    months = evidence.get("months_observed") or 0

    level = 0
    if docs and all(d.get("present") for d in docs):
        level = 1
    if level >= 1 and tests and all(t.get("present") for t in tests):
        level = 2
    if level >= 2 and external and all(
            e.get("receipt_present") and e.get("independent") is True for e in external):
        level = 3
    if level >= 3 and len(set(impls)) >= 2:
        level = 4
    if level >= 4 and len(set(orgs)) >= 2 and months >= 12:
        level = 5
    return GRADES[level]


def gaps(claim: dict, supported: str) -> list[str]:
    out: list[str] = []
    declared = claim.get("grade")
    if declared in GRADES and _rank(declared) > _rank(supported):
        out.append("overclaimed")
    if claim.get("status") == "VERIFIED" and _rank(supported) < 2:
        out.append("verified_without_test")
    falsifier = claim.get("falsifier") or {}
    if any(not falsifier.get(k) for k in FALSIFIER_KEYS):
        out.append("falsifier_missing")
    return out


def run(cases_path: str, now: _dt.datetime) -> dict:
    with open(cases_path, encoding="utf-8") as fh:
        bundle = json.load(fh)

    rejected, agreed = [], 0
    for case in bundle["cases"]:
        claim = case["claim"]
        supported = ceiling(claim.get("evidence") or {})
        got_gaps = gaps(claim, supported)
        mismatches = []
        if supported != case["expect_ceiling"]:
            mismatches.append("ceiling exp %s got %s" % (case["expect_ceiling"], supported))
        if sorted(got_gaps) != sorted(case["expect_gaps"]):
            mismatches.append("gaps exp %s got %s" % (sorted(case["expect_gaps"]), sorted(got_gaps)))
        if mismatches:
            rejected.append({"id": case["id"], "mismatches": mismatches,
                             "ceiling": supported, "gaps": got_gaps})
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
    parser = argparse.ArgumentParser(description="Claim grade skeleton local self-check")
    parser.add_argument("--cases", default=os.path.join(here, "vectors", "claim-grade-verify-cases.json"))
    args = parser.parse_args(argv)
    now = _dt.datetime.now(_dt.timezone.utc)
    report = run(args.cases, now)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
