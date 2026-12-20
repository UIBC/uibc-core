"""Quantified coverage reconciliation: confirmed / corrected / not_found /
not_assessed, with reason codes (G9 / U1, U4).

Why this exists
---------------
A crosswalk answer is honest only as a counted table, not a narrative. The
upstream best practice reports "33 confirmed / 17 corrected / 1 not found",
and an item that was not assessed must carry a reason instead of being silently
read as a miss. This module reconciles:

  * every row's verdict against a fixed vocabulary;
  * every actionable row against a non-empty target reference;
  * every `not_assessed` (and `not_found`) row against a machine reason code;
  * declared totals against the recomputed per-verdict counts.

Verdicts:
  * `confirmed`    - the target was checked and confirmed;
  * `corrected`    - the target was checked and an earlier record was corrected;
  * `not_found`    - the target was checked and nothing matching was found;
  * `not_assessed` - the scope was out of reach; MUST carry a reason code.

A count like "16 of 19 covered" is not a result. The row that says
"S7 declared uncovered but case 42 exercises it" is. Missing reason/ref stays
``UNKNOWN``; an unknown verdict or a contradictory total is ``FAIL``.
"""

from __future__ import annotations

from collections import Counter

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = [
    "VERDICTS",
    "CONFIRMED",
    "CORRECTED",
    "NOT_FOUND",
    "NOT_ASSESSED",
    "REQUIRES_REF",
    "REQUIRES_REASON",
    "audit",
    "reconcile",
]

CONFIRMED = "confirmed"
CORRECTED = "corrected"
NOT_FOUND = "not_found"
NOT_ASSESSED = "not_assessed"

VERDICTS = (CONFIRMED, CORRECTED, NOT_FOUND, NOT_ASSESSED)

REQUIRES_REF = {CONFIRMED, CORRECTED, NOT_FOUND}
REQUIRES_REASON = {NOT_ASSESSED, NOT_FOUND}


def _row_checks(row: dict, index: int) -> list[Check]:
    where = "row[%d]" % index
    checks: list[Check] = []
    verdict = row.get("verdict")

    if verdict not in VERDICTS:
        checks.append(Check("verdict:" + where, FAIL,
                            "unknown verdict %r" % (verdict,)))
        return checks
    checks.append(Check("verdict:" + where + ":" + verdict, PASS, ""))

    ref = row.get("ref")
    if verdict in REQUIRES_REF:
        if ref is None or (isinstance(ref, str) and not ref.strip()):
            checks.append(Check("ref:" + where, UNKNOWN, "target reference absent"))
        elif not isinstance(ref, str):
            checks.append(Check("ref:" + where, FAIL, "target reference must be a string"))

    if verdict in REQUIRES_REASON:
        reason = row.get("reason_code")
        if reason is None or (isinstance(reason, str) and not reason.strip()):
            checks.append(Check("reason:" + where, UNKNOWN,
                                "reason code absent for " + verdict))
        elif not isinstance(reason, str):
            checks.append(Check("reason:" + where, FAIL, "reason code must be a string"))
    return checks


def audit(rows: list[dict], totals: dict | None = None) -> tuple[list[Check], dict]:
    """Reconcile rows; optionally compare declared totals with recomputed counts.

    Returns `(checks, summary)`. `summary` holds per-verdict recomputed counts
    and total rows.
    """
    checks: list[Check] = []
    counts: Counter = Counter()

    if not isinstance(rows, list):
        checks.append(Check("rows:shape", FAIL, "rows must be a list"))
        rows = []
    elif not rows:
        checks.append(Check("rows:nonempty", UNKNOWN, "no coverage rows assessed"))

    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            checks.append(Check("row[%d]:shape" % i, FAIL, "row must be an object"))
            continue
        checks.extend(_row_checks(row, i))
        if row.get("verdict") in VERDICTS:
            counts[row["verdict"]] += 1

    summary = {"rows": len(rows), "counts": {v: counts.get(v, 0) for v in VERDICTS}}

    if totals is not None:
        if not isinstance(totals, dict):
            checks.append(Check("totals:shape", FAIL, "totals must be an object"))
        else:
            for verdict in VERDICTS:
                declared = totals.get(verdict)
                recomputed = counts.get(verdict, 0)
                if verdict not in totals or declared is None:
                    checks.append(Check("totals:" + verdict, UNKNOWN,
                                        "declared total missing for " + verdict))
                elif not isinstance(declared, int) or isinstance(declared, bool) or declared < 0:
                    checks.append(Check("totals:" + verdict, FAIL,
                                        "declared total not a non-negative int"))
                elif declared != recomputed:
                    checks.append(Check("totals:" + verdict, FAIL,
                                        "declared %d, recomputed %d" % (declared, recomputed)))
                else:
                    checks.append(Check("totals:" + verdict, PASS, ""))

            if "rows" not in totals or totals.get("rows") is None:
                checks.append(Check("totals:rows", UNKNOWN, "declared row total missing"))
            elif (not isinstance(totals["rows"], int) or isinstance(totals["rows"], bool)
                  or totals["rows"] != len(rows)):
                checks.append(Check("totals:rows", FAIL,
                                    "declared %r rows, recomputed %d" % (totals["rows"], len(rows))))
            else:
                checks.append(Check("totals:rows", PASS, ""))

    return checks, summary


def reconcile(rows: list[dict], totals: dict | None = None) -> tuple[str, list[Check], dict]:
    """Aggregate to READY / BLOCKED the same way the release gate does."""
    checks, summary = audit(rows, totals)
    if any(c.verdict == FAIL for c in checks):
        return "blocked", checks, summary
    if any(c.verdict == UNKNOWN for c in checks):
        return "blocked", checks, summary
    return "ready", checks, summary
