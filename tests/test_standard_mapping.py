"""G14: cross-standard mapping table audit."""

from uibc_core import standard_mapping as sm
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _rows(**over):
    rows = [
        {"uibc_concept": "evidence_method", "standard_term": "evidence vector grade",
         "standard_ref": "evidence-vectors", "adapter_module": "evidence_method",
         "status": "aligned"},
        {"uibc_concept": "delegation", "standard_term": "delegation token",
         "standard_ref": "RFC8693", "adapter_module": "delegation_propagation",
         "status": "verified"},
        {"uibc_concept": "workload_id", "standard_term": "SVID",
         "standard_ref": "SPIFFE", "adapter_module": "workload_identity",
         "status": "not_assessed", "reason_code": "no-third-party-run"},
    ]
    rows[0].update(over) if "concept" in over else None
    return rows


def test_valid_rows_pass():
    checks = sm.audit_mapping(_rows())
    assert all(c.verdict == PASS or c.verdict == UNKNOWN for c in checks)
    assert not any(c.verdict == FAIL for c in checks)


def test_not_assessed_needs_reason():
    rows = _rows()
    rows[2]["reason_code"] = ""
    checks = sm.audit_mapping(rows)
    assert any(c.verdict == UNKNOWN and "reason" in c.name for c in checks)


def test_duplicate_concept_is_fail():
    rows = _rows() + [{"uibc_concept": "delegation", "standard_term": "x",
                       "standard_ref": "y", "adapter_module": "delegation_propagation",
                       "status": "aligned"}]
    checks = sm.audit_mapping(rows)
    assert any(c.verdict == FAIL and "concept" in c.name for c in checks)


def test_unknown_status_is_fail():
    rows = _rows()
    rows[0]["status"] = "maybe"
    checks = sm.audit_mapping(rows)
    assert any(c.verdict == FAIL and "status" in c.name for c in checks)


def test_lookup_finds_row():
    rows = _rows()
    assert sm.lookup(rows, "delegation")["standard_term"] == "delegation token"
    assert sm.lookup(rows, "absent") is None


def test_unknown_adapter_is_unknown():
    rows = _rows()
    rows[0]["adapter_module"] = "telepathy_adapter"
    checks = sm.audit_mapping(rows)
    assert any(c.verdict == UNKNOWN and "adapter" in c.name for c in checks)


def test_verified_mapping_needs_adapter_and_unhashable_adapter_does_not_crash():
    from uibc_core import standard_mapping as sm
    from uibc_core.release_gate import UNKNOWN, FAIL
    row = {"uibc_concept": "x", "standard_term": "y", "standard_ref": "z", "status": "verified"}
    assert any(c.verdict == UNKNOWN and "adapter" in c.name for c in sm.audit_mapping([row]))
    row["adapter_module"] = ["identity_adapter"]
    assert any(c.verdict == FAIL and "adapter" in c.name for c in sm.audit_mapping([row]))
