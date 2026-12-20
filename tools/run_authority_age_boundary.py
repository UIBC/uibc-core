"""Run the boundary and negative-control vectors, one line per case.

    python tools/run_authority_age_boundary.py

Exit 0 only when every case matches. A case that is *supposed* to be refused
carries ``expect_error`` instead of ``expect_state``: refusing to guess is an
outcome here, and a case that silently produced a verdict would be the
failure.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from uibc_core.authority_age import (
    commit_recheck,
    commit_recheck_from_history,
    decision_record,
)

CASES = (Path(__file__).resolve().parent.parent / "vectors"
         / "authority-age-boundary" / "cases.json")


def run(case):
    if case.get("kind") == "history":
        return commit_recheck_from_history(case["histories"], case["commit_at"], case["bounds"])
    if case.get("kind") == "commit":
        return commit_recheck(case["answers"], case["commit_at"], case["bounds"])
    return decision_record(case["validation_at"], case["decision_at"],
                           case["answers"], case["bounds"], **case.get("kwargs", {}))


def main(argv=None) -> int:
    doc = json.loads(CASES.read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", help="run only this case id")
    args = parser.parse_args(argv)
    cases = doc["cases"]
    if args.case is not None:
        cases = [c for c in cases if c["id"] == args.case]
        if not cases:
            print("unknown case id: %s" % args.case)
            return 2
    bad = 0
    print("schema: %s   as_of: %s   cases: %d" % (doc["schema"], doc["as_of"], len(cases)))
    for case in cases:
        want_err = case.get("expect_error")
        try:
            result = run(case)
        except ValueError as exc:
            got = "error: %s" % exc
            ok = bool(want_err) and want_err in str(exc)
            print("%-22s want %-14s %s   %s" % (case["id"], "error",
                  "ok" if ok else "MISMATCH", case["why"]))
            if not ok:
                bad += 1
                print("       got only: %s" % got)
            continue
        except Exception as exc:                                  # noqa: BLE001
            bad += 1
            print("%-22s CRASH %s: %s" % (case["id"], type(exc).__name__, exc))
            print("       why: %s" % case["why"])
            continue
        if want_err:
            bad += 1
            print("%-22s want error, got a verdict %s   MISMATCH" % (case["id"], result.get("state")))
            continue
        got, want = result["state"], case["expect_state"]
        if got != want:
            bad += 1
            print("%-22s got %-12s want %-12s MISMATCH" % (case["id"], got, want))
            print("       why: %s" % case["why"])
        else:
            print("%-22s got %-12s want %-12s ok" % (case["id"], got, want))
    print("\n%d case(s), %d mismatch(es)" % (len(cases), bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
