#!/usr/bin/env python3
"""七态迁移状态机骨架 · 纯 stdlib 自检。

合法/非法转移、证据/复权/理由要求对接在位 `trust_state.py`；本包不实现签名或
符合性判定。用法:
  python verify_state_transition_verify.py [--cases vectors/state-transition-verify-cases.json]
退出码: 0 全部一致；2 存在不一致。external_run=false。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

SCHEMA = "uibc-state-transition-verify-report/1"
NEVER = {"INVALID"}
REINSTATEMENT = {"REVOKED"}
DOWNGRADES = {
    "VERIFIED": {"INVALID", "REVOKED", "EXPIRED", "INCONCLUSIVE"},
    "REVOKED": {"INVALID", "EXPIRED"},
    "EXPIRED": {"INVALID", "REVOKED"},
    "INCONCLUSIVE": {"INVALID", "REVOKED", "EXPIRED", "UNRESOLVED", "UNSUPPORTED"},
    "UNRESOLVED": {"INCONCLUSIVE", "UNSUPPORTED", "INVALID"},
    "UNSUPPORTED": {"INCONCLUSIVE", "UNRESOLVED"},
}
LATERAL = {"UNSUPPORTED": {"UNRESOLVED"}, "UNRESOLVED": {"UNSUPPORTED"}}
REASON_REQUIRED = {"REVOKED", "EXPIRED"}


def _status(prior: str, new: str) -> str:
    if prior == new:
        return "no-op"
    if new == "VERIFIED":
        if prior in NEVER:
            return "forbidden"
        if prior in REINSTATEMENT:
            return "with_evidence_and_reinstatement"
        return "with_evidence"
    if new in DOWNGRADES.get(prior, frozenset()):
        return "allowed"
    if new in LATERAL.get(prior, frozenset()):
        return "allowed"
    return "forbidden"


def adjudicate(case: dict):
    prior, new = case["prior"], case["new"]
    evidence = case.get("evidence") or []
    reinstated = case.get("reinstated", False)
    reason = case.get("reason") or ""
    status = _status(prior, new)

    if status == "forbidden":
        return None, "forbidden"
    if status.startswith("with_evidence") and not evidence:
        return None, "evidence_required"
    if status == "with_evidence_and_reinstatement" and not reinstated:
        return None, "reinstatement_required"
    if new in REASON_REQUIRED and new != prior and not reason.strip():
        return None, "reason_required"
    return status, None


def run(cases_path: str, now: _dt.datetime) -> dict:
    with open(cases_path, encoding="utf-8") as fh:
        bundle = json.load(fh)

    rejected, agreed = [], 0
    for case in bundle["cases"]:
        rule, reject = adjudicate(case)
        mismatches = []
        if case.get("expect_rule") is not None:
            if rule != case["expect_rule"]:
                mismatches.append("rule exp %s got %s" % (case["expect_rule"], rule))
        if case.get("expect_reject") is not None:
            if reject != case["expect_reject"]:
                mismatches.append("reject exp %s got %s" % (case["expect_reject"], reject))
        if mismatches:
            rejected.append({"id": case["id"], "mismatches": mismatches, "rule": rule, "reject": reject})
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
    parser = argparse.ArgumentParser(description="Seven-state transition skeleton local self-check")
    parser.add_argument("--cases", default=os.path.join(here, "vectors", "state-transition-verify-cases.json"))
    args = parser.parse_args(argv)
    now = _dt.datetime.now(_dt.timezone.utc)
    report = run(args.cases, now)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["verdict"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
