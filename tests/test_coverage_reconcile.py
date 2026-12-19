"""G9: confirmed/corrected/not_found/not_assessed reconciliation."""

from uibc_core import coverage_reconcile as cr
from uibc_core.release_gate import UNKNOWN, FAIL


def test_valid_rows_match_totals_ready():
    rows = [
        {"ref": "R1", "verdict": "confirmed"},
        {"ref": "R2", "verdict": "corrected"},
        {"ref": "R3", "verdict": "not_found", "reason_code": "absent-in-source"},
        {"ref": "R4", "verdict": "not_assessed", "reason_code": "scope-out-of-reach"},
    ]
    totals = {"confirmed": 1, "corrected": 1, "not_found": 1,
              "not_assessed": 1, "rows": 4}
    status, checks, summary = cr.reconcile(rows, totals)
    assert status == "ready"
    assert summary["counts"]["confirmed"] == 1
    assert summary["rows"] == 4


def test_not_assessed_needs_reason():
    rows = [{"ref": "R4", "verdict": "not_assessed"}]
    checks, _ = cr.audit(rows)
    assert any(c.verdict == UNKNOWN and "reason" in c.name for c in checks)


def test_unknown_verdict_is_fail():
    rows = [{"ref": "R1", "verdict": "maybe"}]
    checks, _ = cr.audit(rows)
    assert any(c.verdict == FAIL and "verdict" in c.name for c in checks)


def test_actionable_row_needs_ref():
    rows = [{"verdict": "confirmed"}]
    checks, _ = cr.audit(rows)
    assert any(c.verdict == UNKNOWN and "ref" in c.name for c in checks)


def test_total_mismatch_is_fail():
    rows = [{"ref": "R1", "verdict": "confirmed"}]
    totals = {"confirmed": 2}
    checks, _ = cr.audit(rows, totals)
    assert any(c.verdict == FAIL and "totals:confirmed" in c.name for c in checks)


def test_not_found_needs_reason_code():
    rows = [{"ref": "R3", "verdict": "not_found"}]
    checks, _ = cr.audit(rows)
    assert any(c.verdict == UNKNOWN and "reason" in c.name for c in checks)


def test_empty_rows_and_partial_totals_are_not_ready():
    status, checks, _ = cr.reconcile([])
    assert status == "blocked"
    assert any(c.verdict == UNKNOWN and "nonempty" in c.name for c in checks)

    checks, _ = cr.audit([{"ref": "R1", "verdict": "confirmed"}], {"confirmed": 1})
    assert any(c.verdict == UNKNOWN and c.name.startswith("totals:") for c in checks)
    assert any(c.verdict == UNKNOWN and "rows" in c.name for c in checks)

    checks, _ = cr.audit([{"ref": 0, "verdict": "confirmed"}])
    assert any(c.verdict == FAIL and c.name == "ref:row[0]" for c in checks)
    checks, _ = cr.audit([{"ref": "R1", "verdict": "confirmed"}],
                         {"confirmed": 1, "corrected": 0, "not_found": 0,
                          "not_assessed": 0, "rows": True})
    assert any(c.verdict == FAIL and c.name == "totals:rows" for c in checks)
