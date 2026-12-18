#!/usr/bin/env python3
"""幻影留痕哈希链骨架 · 纯 stdlib 自检。

seq 连续、链接闭合、摘要重算、幻影计数；空/删除日志不可区分。范围仅内部
一致，无签名/见证/外锚。用法:
  python verify_phantom_log_verify.py [--cases vectors/phantom-log-verify-cases.json]
退出码: 0 全部一致；2 存在不一致。external_run=false。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

SCHEMA = "uibc-phantom-log-verify-report/1"
GENESIS = "sha256:genesis"
DECISIONS = {"ALLOW", "HOLD", "DENY"}


def _hash(body: dict) -> str:
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def adjudicate(case: dict):
    if case.get("no_log"):
        return "INCONCLUSIVE", ["no_log"], 0
    entries = case["entries"]
    if not entries:
        return "INCONCLUSIVE", ["log_empty"], 0

    problems: list[str] = []
    prev = GENESIS
    phantom = 0
    for idx, e in enumerate(entries, start=1):
        if e.get("seq") != idx:
            problems.append("sequence_gap")
        if e.get("prev") != prev:
            problems.append("broken_link")
        body = {k: v for k, v in e.items() if k != "entry_hash"}
        if not e.get("entry_hash") or e["entry_hash"] != _hash(body):
            problems.append("content_edited")
        if e.get("decision") not in DECISIONS:
            problems.append("unknown_decision")
        if e.get("phantom") or not e.get("executed"):
            phantom += 1
        prev = e.get("entry_hash", prev)

    problems = sorted(set(problems))
    result = "FAIL" if problems else "PASS"
    return result, problems, phantom


def run(cases_path: str, now: _dt.datetime) -> dict:
    with open(cases_path, encoding="utf-8") as fh:
        bundle = json.load(fh)

    rejected, agreed = [], 0
    for case in bundle["cases"]:
        result, problems, phantom = adjudicate(case)
        mismatches = []
        if result != case["expect_result"]:
            mismatches.append("result exp %s got %s" % (case["expect_result"], result))
        if problems != sorted(case["expect_problems"]):
            mismatches.append("problems exp %s got %s" % (sorted(case["expect_problems"]), problems))
        if phantom != case["expect_phantom"]:
            mismatches.append("phantom exp %s got %s" % (case["expect_phantom"], phantom))
        if mismatches:
            rejected.append({"id": case["id"], "mismatches": mismatches,
                             "result": result, "problems": problems, "phantom": phantom})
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
    parser = argparse.ArgumentParser(description="Phantom log skeleton local self-check")
    parser.add_argument("--cases", default=os.path.join(here, "vectors", "phantom-log-verify-cases.json"))
    args = parser.parse_args(argv)
    now = _dt.datetime.now(_dt.timezone.utc)
    report = run(args.cases, now)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
