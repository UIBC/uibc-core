#!/usr/bin/env python3
"""不可比三态（DEFECT / GAP / UNKNOWN）骨架 · 纯 stdlib 自检。

分类与归因对接在位 `capabilities.py`：SHARED / CAPABILITY_GAP_A /
CAPABILITY_GAP_B / UNKNOWN；schema 问题与未知词表检查记 defect，单边沉默记
capability gap。本包不实现声明符合性套件，不联网、不引第三方。

用法:
  python verify_capability_comparison_verify.py [--cases vectors/capability-comparison-verify-cases.json]
退出码: 0 全部一致；2 存在不一致。external_run=false。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

SCHEMA = "uibc-capability-comparison-verify-report/1"
LEGAL_DISPOSITIONS = {"PASS", "FAIL", "INCONCLUSIVE"}
LEGAL_FIELDS = {"basis", "evidence", "reproduce", "remediation", "limitations"}


def _canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _digest(payload: dict) -> str:
    core = {k: v for k, v in payload.items() if k != "digest"}
    return "sha256:" + hashlib.sha256(_canonical(core)).hexdigest()


def _check_decl(decl, side, basis, defects, gaps):
    if not isinstance(decl, dict):
        defects.append({"side": side, "code": "NOT_AN_OBJECT", "detail": "declaration must be an object"})
        return False
    for key, kind in (("verifier", str), ("spec_version", str), ("checks", list),
                      ("dispositions", list), ("fields", list)):
        value = decl.get(key)
        if value is None:
            defects.append({"side": side, "code": "MISSING_FIELD", "detail": key})
        elif not isinstance(value, kind):
            defects.append({"side": side, "code": "WRONG_TYPE", "detail": key})
    if any(d["side"] == side and d["code"] in {"MISSING_FIELD", "WRONG_TYPE"} for d in defects):
        return False

    if not decl["checks"]:
        defects.append({"side": side, "code": "NO_CHECKS"})
    for cid in decl["checks"]:
        if not isinstance(cid, str) or not cid:
            defects.append({"side": side, "code": "BAD_CHECK_ID", "detail": repr(cid)})
    for d in decl["dispositions"]:
        if d not in LEGAL_DISPOSITIONS:
            defects.append({"side": side, "code": "UNKNOWN_DISPOSITION", "detail": d})
    if "digest" in decl and _digest(decl) != decl["digest"]:
        defects.append({"side": side, "code": "DIGEST_MISMATCH"})
    return True


def compare(a: dict, b: dict, basis):
    defects, gaps = [], []
    ok_a = _check_decl(a, "A", basis, defects, gaps)
    ok_b = _check_decl(b, "B", basis, defects, gaps)

    shared = sorted(set(a["checks"]) & set(b["checks"])) if ok_a and ok_b else []
    only_a = sorted(set(a["checks"]) - set(b["checks"])) if ok_a and ok_b else []
    only_b = sorted(set(b["checks"]) - set(a["checks"])) if ok_a and ok_b else []

    if defects:
        # 声明无法读取或词表/版本有问题：不归因单边沉默（对齐在位 compare 早退）。
        return {"comparable": False, "compatible": False,
                "shared": shared, "only_a": only_a, "only_b": only_b,
                "defects": defects, "gaps": []}

    for cid in only_a:
        if cid in basis:
            gaps.append({"check": cid, "absent_from": "B", "kind": "CHECK"})
        else:
            defects.append({"side": "A", "code": "UNKNOWN_CHECK", "detail": cid})
    for cid in only_b:
        if cid in basis:
            gaps.append({"check": cid, "absent_from": "A", "kind": "CHECK"})
        else:
            defects.append({"side": "B", "code": "UNKNOWN_CHECK", "detail": cid})

    for d in sorted(LEGAL_DISPOSITIONS - set(a["dispositions"])):
        gaps.append({"check": None, "absent_from": "A", "kind": "DISPOSITION", "name": d})
    for f in sorted(LEGAL_FIELDS - set(a["fields"])):
        gaps.append({"check": None, "absent_from": "A", "kind": "FIELD", "name": f})
    for d in sorted(LEGAL_DISPOSITIONS - set(b["dispositions"])):
        gaps.append({"check": None, "absent_from": "B", "kind": "DISPOSITION", "name": d})
    for f in sorted(LEGAL_FIELDS - set(b["fields"])):
        gaps.append({"check": None, "absent_from": "B", "kind": "FIELD", "name": f})

    if a["spec_version"] != b["spec_version"]:
        defects.append({"side": "both", "code": "SPEC_VERSION_DIFFERS",
                        "detail": "%s vs %s" % (a["spec_version"], b["spec_version"])})

    comparable = bool(shared) and not defects
    compatible = bool(comparable and not gaps)
    return {"comparable": comparable, "compatible": compatible,
            "shared": shared, "only_a": only_a, "only_b": only_b,
            "defects": defects, "gaps": gaps}


def _defect_key(d):
    return d.get("code")


def _gap_key(g):
    return (g.get("check"), g.get("absent_from"), g.get("kind"), g.get("name"))


def run(cases_path: str, now: _dt.datetime) -> dict:
    with open(cases_path, encoding="utf-8") as fh:
        bundle = json.load(fh)

    rejected, agreed = [], 0
    for case in bundle["cases"]:
        got = compare(case["A"], case["B"], set(case["basis_checks"]))
        exp = case["expect"]
        mismatches = []
        if got["comparable"] != exp["comparable"]:
            mismatches.append("comparable exp %s got %s" % (exp["comparable"], got["comparable"]))
        if got["compatible"] != exp["compatible"]:
            mismatches.append("compatible exp %s got %s" % (exp["compatible"], got["compatible"]))
        if sorted(map(_defect_key, got["defects"])) != sorted(_defect_key(d) for d in exp["defects"]):
            mismatches.append("defects exp %s got %s" % (
                sorted(map(_defect_key, exp["defects"])), sorted(map(_defect_key, got["defects"]))))
        if sorted(map(_gap_key, got["gaps"])) != sorted(_gap_key(g) for g in exp["gaps"]):
            mismatches.append("gaps exp %s got %s" % (
                sorted(map(_gap_key, exp["gaps"])), sorted(map(_gap_key, got["gaps"]))))
        if mismatches:
            rejected.append({"id": case["id"], "mismatches": mismatches, **got})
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
    parser = argparse.ArgumentParser(description="Capability three-state skeleton local self-check")
    parser.add_argument("--cases", default=os.path.join(here, "vectors", "capability-comparison-verify-cases.json"))
    args = parser.parse_args(argv)
    now = _dt.datetime.now(_dt.timezone.utc)
    report = run(args.cases, now)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
