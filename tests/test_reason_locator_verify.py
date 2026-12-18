#!/usr/bin/env python3
"""拒绝理由定位骨架 · 纯 stdlib 自检。

locator 路径/行/子串解析、越界与遍历拦截、code 非空与去重；只定位字节存在，
不判理由对错。对接在位 `reason_locator.py`。用法:
  python verify_reason_locator_verify.py [--cases vectors/reason-locator-verify-cases.json]
退出码: 0 全部一致；2 存在不一致。external_run=false。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

SCHEMA = "uibc-reason-locator-verify-report/1"


def _safe_path(rel: str):
    if not rel or rel.startswith(("/", "\\")) or ":" in rel:
        return False, "not_repo_relative"
    parts = rel.replace("\\", "/").split("/")
    if any(p in ("..", ".") for p in parts):
        return False, "traversal"
    return True, ""


def resolve(files: dict, loc: dict):
    ok, why = _safe_path(loc["path"])
    if not ok:
        return False, why
    lines = files.get(loc["path"])
    if lines is None:
        return False, "no_such_file"
    if loc["line"] < 1:
        return False, "line_invalid"
    if loc["line"] > len(lines):
        return False, "line_out_of_range"
    needle = loc["needle"]
    if not needle:
        return False, "needle_empty"
    if needle not in lines[loc["line"] - 1]:
        return False, "needle_missing"
    return True, ""


def adjudicate(case: dict):
    problems: list[str] = []
    codes = []
    verdict = "PASS"

    for r in case["reasons"]:
        code = (r.get("code") or "").strip()
        message = (r.get("message") or "").strip()
        if not code:
            problems.append("unknown_code")
            verdict = "UNKNOWN"
            continue
        if not message:
            problems.append("unknown_message")
            verdict = "UNKNOWN"
            continue
        codes.append(code)
        ok, why = resolve(case["files"], r["locator"])
        if not ok:
            problems.append(why)
            verdict = "FAIL"

    dupes = sorted({c for c in codes if codes.count(c) > 1})
    if dupes:
        problems.append("duplicate_code")
        verdict = "FAIL"

    return verdict, sorted(set(problems))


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
    parser = argparse.ArgumentParser(description="Reason locator skeleton local self-check")
    parser.add_argument("--cases", default=os.path.join(here, "vectors", "reason-locator-verify-cases.json"))
    args = parser.parse_args(argv)
    now = _dt.datetime.now(_dt.timezone.utc)
    report = run(args.cases, now)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
