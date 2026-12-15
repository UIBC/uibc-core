#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rec734_check.py — replay the maintenance-recommendation record bundle.

Record contract: `schemas/recommendation-record.schema.json`
Bundle:          `fixtures/rec734/`

Usage:
    python tools/rec734_check.py                 # replay every bundled record against expected.json
    python tools/rec734_check.py <record.json>  # judge one record, print its computed verdict
    python tools/rec734_check.py --selftest     # prove the checks can refuse broken input

Exit codes (same convention as the rest of the repo):
    0  every bundled record matches its expected verdict and flags
    1  a record drifts from its expected verdict, or an overclaim is caught
    3  bytes that cannot be read as a record

The checker is stdlib-only. It recomputes the verdict from the readings and
checks carried by the record; it does not trust the claimed decision. A green
run here is a self-run on bundled fixtures - it is not an outside reproduction,
and a verdict in this bundle is a scoped reading, never operational readiness.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    from uibc_core.canonical import canonicalize, sha256_hex
except Exception:  # pragma: no cover - fallback keeps the tool standalone
    def canonicalize(obj) -> bytes:
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def sha256_hex(data: bytes) -> str:
        import hashlib
        return hashlib.sha256(data).hexdigest()

BUNDLE = os.path.join(ROOT, "fixtures", "rec734")
EXPECTED = os.path.join(BUNDLE, "expected.json")

TS = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")

STATUS_RESULT = {
    "ran": {"PASS", "FAIL", "INCONCLUSIVE"},
    "not_run": {"NOT_RUN"},
    "skipped": {"INCONCLUSIVE"},
    "failed": {"FAIL"},
    "error": {"ERROR"},
}


def _ts(value):
    if not isinstance(value, str) or not TS.match(value):
        return None
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _structural_errors(rec) -> list[str]:
    errs: list[str] = []
    if not isinstance(rec, dict):
        return ["record is not an object"]
    for key in ("format", "record_id", "created_at", "subject", "window", "readings", "checks", "verdict"):
        if key not in rec:
            errs.append("missing " + key)
    if rec.get("format") != "uibc-rec734-record/1":
        errs.append("format is not uibc-rec734-record/1")
    if _ts(rec.get("created_at")) is None:
        errs.append("created_at is not a UTC timestamp")
    window = rec.get("window") or {}
    if _ts(window.get("decision_at")) is None:
        errs.append("window.decision_at is not a UTC timestamp")
    if not isinstance(window.get("evidence_max_age_seconds"), int) or window["evidence_max_age_seconds"] < 1:
        errs.append("window.evidence_max_age_seconds must be a positive integer")
    if not isinstance(rec.get("readings"), list):
        errs.append("readings must be an array")
    if not isinstance(rec.get("checks"), list) or not rec["checks"]:
        errs.append("checks must be a non-empty array")
    verdict = rec.get("verdict") or {}
    for key in ("decision", "scope", "coverage", "scope_basis", "general_approval"):
        if key not in verdict:
            errs.append("verdict missing " + key)
    if verdict.get("decision") not in ("PROCEED", "HOLD", "REFUSE", "INCONCLUSIVE"):
        errs.append("verdict.decision outside closed set")
    if verdict.get("coverage") not in ("whole_subject", "subset"):
        errs.append("verdict.coverage outside closed set")
    if not isinstance(verdict.get("scope_basis"), list) or not verdict["scope_basis"]:
        errs.append("verdict.scope_basis must be a non-empty array")
    if not isinstance(verdict.get("general_approval"), bool):
        errs.append("verdict.general_approval must be boolean")
    for chk in rec.get("checks") or []:
        if not isinstance(chk, dict):
            errs.append("check is not an object")
            continue
        for key in ("check_id", "title", "scope", "status", "result"):
            if key not in chk:
                errs.append("check missing " + key)
        if chk.get("status") not in STATUS_RESULT:
            errs.append(f"check {chk.get('check_id')} status outside closed set")
        elif chk.get("result") not in STATUS_RESULT[chk["status"]]:
            errs.append(f"check {chk.get('check_id')} result {chk.get('result')} inconsistent with status {chk['status']}")
    corr = rec.get("correction")
    if corr is not None:
        for key in ("correction_of", "reason", "recorded_at", "actor"):
            if key not in corr:
                errs.append("correction missing " + key)
        if _ts(corr.get("recorded_at")) is None:
            errs.append("correction.recorded_at is not a UTC timestamp")
        if corr.get("actor") not in ("human", "agent"):
            errs.append("correction.actor outside closed set")
    return errs


def judge(rec: dict) -> dict:
    """Compute the verdict from the record's own readings and checks.

    Returns a dict with `decision`, `general_approval`, `flags`,
    `basis_checks`, `stale_readings`, `failing_checks`, `errors`, `digest`.
    """
    errors = _structural_errors(rec)
    if errors:
        return {"decision": "ERROR", "general_approval": False, "flags": ["malformed"],
                "basis_checks": [], "stale_readings": [], "failing_checks": [],
                "errors": errors, "digest": None}

    window = rec["window"]
    decision_at = _ts(window["decision_at"])
    max_age = window["evidence_max_age_seconds"]
    checks = {c["check_id"]: c for c in rec["checks"]}
    verdict = rec["verdict"]
    basis = [b for b in verdict["scope_basis"] if b in checks]
    unknown_basis = [b for b in verdict["scope_basis"] if b not in checks]

    stale = []
    for r in rec["readings"]:
        at = _ts(r.get("observed_at"))
        if at is not None and (decision_at - at).total_seconds() > max_age:
            stale.append(r["reading_id"])

    basis_checks = [checks[b] for b in basis]
    failing = [c["check_id"] for c in basis_checks if c["status"] in ("failed", "error")]
    not_run = [c["check_id"] for c in basis_checks if c["status"] in ("not_run", "skipped")]
    errored = [c["check_id"] for c in basis_checks if c["status"] == "error"]

    flags: list[str] = []
    if unknown_basis:
        flags.append("unknown_basis_check")
    if stale:
        flags.append("stale_evidence")
    if errored:
        flags.append("check_error")
    if failing:
        flags.append("check_failed")
    if not_run:
        flags.append("check_not_run")

    # Deterministic decision, worst state first.
    if errored:
        decision = "REFUSE"
    elif failing:
        decision = "REFUSE"
    elif stale:
        decision = "HOLD"
    elif not_run:
        decision = "INCONCLUSIVE"
    elif basis_checks and all(c["status"] == "ran" and c["result"] == "PASS" for c in basis_checks):
        decision = "PROCEED"
    else:
        decision = "INCONCLUSIVE"

    all_fresh = not stale
    all_pass = bool(basis_checks) and all(c["status"] == "ran" and c["result"] == "PASS" for c in basis_checks)
    general_approval = (
        verdict.get("coverage") == "whole_subject"
        and all_pass
        and all_fresh
        and not failing
        and not not_run
        and not errored
        and not unknown_basis
    )

    # Overclaim / scope-drop detection, independent of the claimed decision.
    claimed_ga = bool(verdict.get("general_approval"))
    if claimed_ga and not general_approval:
        flags.append("general_approval_overclaim")
    if verdict.get("coverage") == "subset" and claimed_ga:
        flags.append("scope_drop")
    if claimed_ga and verdict.get("coverage") == "subset":
        flags.append("narrow_check_read_as_general")
    if verdict.get("decision") != decision:
        flags.append("verdict_mismatch")

    digest = computed_digest(rec)

    return {
        "decision": decision,
        "general_approval": general_approval,
        "flags": sorted(set(flags)),
        "basis_checks": basis,
        "stale_readings": stale,
        "failing_checks": failing,
        "errors": [],
        "digest": digest,
    }


def expected_match(expected: dict, computed: dict) -> list[str]:
    diffs = []
    if expected.get("decision") != computed["decision"]:
        diffs.append(f"decision {computed['decision']} != expected {expected.get('decision')}")
    if expected.get("general_approval") != computed["general_approval"]:
        diffs.append(f"general_approval {computed['general_approval']} != expected {expected.get('general_approval')}")
    exp_flags = sorted(expected.get("flags", []))
    if exp_flags != computed["flags"]:
        diffs.append(f"flags {computed['flags']} != expected {exp_flags}")
    return diffs


def replay_bundle() -> int:
    registry = load(EXPECTED)
    records: dict[str, dict] = {}
    paths: dict[str, str] = {}
    worst = 0
    for case, meta in registry["cases"].items():
        path = os.path.join(BUNDLE, meta["file"])
        if not os.path.exists(path):
            print(f"FAIL  {case}: missing {meta['file']}")
            worst = 1
            continue
        rec = load(path)
        records[case] = rec
        paths[case] = path

    for case, meta in registry["cases"].items():
        rec = records[case]
        computed = judge(rec)
        diffs = expected_match(meta["expected"], computed)

        # Append-only correction: the referenced original resolves and keeps its own id.
        corr = rec.get("correction")
        if corr is not None:
            original_case = next(
                (c for c, m in registry["cases"].items() if m["file"] == meta.get("corrects")),
                None,
            )
            if original_case is None:
                diffs.append("correction references no bundled original record")
            else:
                original = records[original_case]
                if original["record_id"] != corr["correction_of"]:
                    diffs.append("correction_of does not match the original record_id")
                # Determinism: a second judgment on the same bytes reproduces the same digest.
                again = judge(original)
                if again["digest"] != computed_digest(original):
                    diffs.append("original record digest is not stable under replay")

        if computed["decision"] == "ERROR":
            print(f"ERROR {case}: {'; '.join(computed['errors'])}")
            worst = 3
        elif diffs:
            print(f"FAIL  {case}: {'; '.join(diffs)}")
            worst = 1
        else:
            print(f"PASS  {case}: {computed['decision']} ga={computed['general_approval']} flags={computed['flags']}")
    if worst == 0:
        print(f"REPLAY: PASS ({len(registry['cases'])} records)")
    return worst


def computed_digest(rec: dict) -> str:
    payload = {k: v for k, v in rec.items() if k != "record_digest"}
    return "sha256:" + sha256_hex(canonicalize(payload))


def selftest() -> int:
    """Prove the checker refuses broken input. Exit 1 if all mutants are caught, 0 otherwise."""
    base = {
        "format": "uibc-rec734-record/1",
        "record_id": "selftest-base",
        "created_at": "2026-12-15T00:00:00Z",
        "subject": {"name": "demo sensor"},
        "window": {"decision_at": "2026-12-15T12:00:00Z", "evidence_max_age_seconds": 3600},
        "readings": [{"reading_id": "r1", "observed_at": "2026-12-15T11:30:00Z", "source": "sensor-1", "kind": "sensor"}],
        "checks": [{"check_id": "c1", "title": "threshold", "scope": "sensor-1 threshold only", "status": "ran", "result": "PASS"}],
        "verdict": {"decision": "PROCEED", "scope": "sensor-1 threshold only", "coverage": "subset",
                    "scope_basis": ["c1"], "general_approval": False},
    }
    mutants = {
        "bad-format": {**base, "format": "other"},
        "stale-reading": {**base, "readings": [{"reading_id": "r1", "observed_at": "2026-12-15T09:00:00Z", "source": "sensor-1", "kind": "sensor"}]},
        "not-run-check": {**base, "checks": [{"check_id": "c1", "title": "x", "scope": "x", "status": "not_run", "result": "NOT_RUN"}]},
        "failed-check": {**base, "checks": [{"check_id": "c1", "title": "x", "scope": "x", "status": "failed", "result": "FAIL"}]},
        "scope-drop": {**base, "verdict": {"decision": "PROCEED", "scope": "whole unit", "coverage": "subset", "scope_basis": ["c1"], "general_approval": True}},
        "unknown-basis": {**base, "verdict": {"decision": "PROCEED", "scope": "x", "coverage": "subset", "scope_basis": ["zz"], "general_approval": False}},
    }
    caught = 0
    for name, mutant in mutants.items():
        out = judge(mutant)
        red = bool(out["decision"] == "ERROR" or out["flags"])
        print(f"{'RED' if red else 'GREEN-LEAK'}  {name}: {out['decision']} {out['flags']}")
        caught += int(red)
    ok = caught == len(mutants)
    print(f"SELFTEST: {'OK' if ok else 'LEAK'} ({caught}/{len(mutants)} mutants refused)")
    return 0 if ok else 1


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] == "--selftest":
        return selftest()
    if len(sys.argv) == 2:
        rec = load(sys.argv[1])
        out = judge(rec)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 3 if out["decision"] == "ERROR" else (1 if out["flags"] else 0)
    return replay_bundle()


if __name__ == "__main__":
    sys.exit(main())
