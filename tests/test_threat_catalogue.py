"""G6: threat catalogue and honest open status."""

from uibc_core import threat_catalogue as tc
from uibc_core.release_gate import UNKNOWN, FAIL


def _catalogue(**over):
    cat = {
        "families": ["identity", "delegation", "memory"],
        "threats": [
            {"id": "T1", "family": "identity", "description": "spoof",
             "mitigations": ["probe:id-01"], "status": "covered"},
            {"id": "T2", "family": "delegation", "description": "overreach",
             "mitigations": [], "status": "open"},
            {"id": "T3", "family": "memory", "description": "resurrection",
             "mitigations": ["probe:mem-01"], "status": "partial"},
        ],
    }
    cat.update(over)
    return cat


def test_valid_catalogue_passes():
    checks = tc.audit_catalogue(_catalogue())
    assert not any(c.verdict == FAIL for c in checks)


def test_covered_without_mitigation_is_fail():
    cat = _catalogue(threats=[{"id": "T1", "family": "identity",
                               "description": "spoof", "mitigations": [], "status": "covered"}])
    checks = tc.audit_catalogue(cat)
    assert any(c.verdict == FAIL and "mitigation" in c.name for c in checks)


def test_unknown_family_is_fail():
    cat = _catalogue(threats=[{"id": "T1", "family": "telepathy",
                               "description": "x", "mitigations": [], "status": "open"}])
    checks = tc.audit_catalogue(cat)
    assert any(c.verdict == FAIL and "family" in c.name for c in checks)


def test_duplicate_threat_id_is_fail():
    cat = _catalogue(threats=[
        {"id": "T1", "family": "identity", "description": "a", "mitigations": ["p"], "status": "covered"},
        {"id": "T1", "family": "memory", "description": "b", "mitigations": ["p"], "status": "open"},
    ])
    checks = tc.audit_catalogue(cat)
    assert any(c.verdict == FAIL and "id" in c.name for c in checks)


def test_open_threats_listed():
    cat = _catalogue()
    ids = {t["id"] for t in tc.open_threats(cat)}
    assert ids == {"T2", "T3"}


def test_missing_family_coverage_is_unknown():
    cat = _catalogue(families=["identity", "delegation", "memory", "supply_chain"])
    checks = tc.audit_catalogue(cat)
    assert any(c.verdict == UNKNOWN and "family-coverage" in c.name for c in checks)


def test_open_threats_includes_unknown_or_missing_status():
    from uibc_core import threat_catalogue as tc
    cat = {"threats": [{"id": "a", "status": "covered", "mitigations": ["m"]},
                       {"id": "b", "status": "ghost"}, {"id": "c"},
                       {"id": "d", "status": "covered", "mitigations": []}]}
    ids = [t["id"] for t in tc.open_threats(cat)]
    assert ids == ["b", "c", "d"]
