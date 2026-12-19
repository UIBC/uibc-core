"""C9: offline-verifiable execution boundary constraints."""

from uibc_core import boundary_constraints as bc
from uibc_core.release_gate import UNKNOWN, FAIL


def _record(**over):
    record = {
        "agent_id": "a1",
        "allowed_ips": ["10.0.0.1"],
        "time_window": {"not_before": "2026-12-01T00:00:00Z",
                        "not_after": "2026-12-31T23:59:59Z"},
        "allowed_resources": ["r1"],
        "current": {"source_ip": "10.0.0.1", "at": "2026-12-18T12:00:00Z", "resource": "r1"},
    }
    record.update(over)
    return record


def test_within_boundary_passes():
    checks = bc.audit_boundary(_record())
    assert not any(c.verdict == FAIL for c in checks), [(c.name, c.reason) for c in checks]
    assert bc.boundary_report(_record())["within_boundary"] is True


def test_time_is_compared_as_an_instant_not_a_string():
    # 23:00-02:00 is 01:00Z, inside the window although it sorts before it.
    inside = _record()
    inside["current"]["at"] = "2026-11-30T23:00:00-02:00"
    assert not any(c.verdict == FAIL and "time" in c.name for c in bc.audit_boundary(inside))
    assert bc.boundary_report(inside)["within_boundary"] is True

    # 01:00+02:00 is 23:00Z the previous day, outside although it sorts inside.
    outside = _record()
    outside["current"]["at"] = "2026-12-01T01:00:00+02:00"
    assert any(c.verdict == FAIL and "time" in c.name for c in bc.audit_boundary(outside))
    assert bc.boundary_report(outside)["within_boundary"] is False


def test_ip_outside_is_fail():
    record = _record()
    record["current"]["source_ip"] = "20.0.0.9"
    checks = bc.audit_boundary(record)
    assert any(c.verdict == FAIL and "ip" in c.name for c in checks)
    assert bc.boundary_report(record)["within_boundary"] is False


def test_time_outside_is_fail():
    record = _record()
    record["current"]["at"] = "2027-01-01T00:00:00Z"
    checks = bc.audit_boundary(record)
    assert any(c.verdict == FAIL and "time" in c.name for c in checks)


def test_resource_outside_is_fail():
    record = _record()
    record["current"]["resource"] = "r9"
    checks = bc.audit_boundary(record)
    assert any(c.verdict == FAIL and "resource" in c.name for c in checks)


def test_empty_record_is_unknown():
    checks = bc.audit_boundary({})
    assert any(c.verdict == UNKNOWN for c in checks)
    assert bc.boundary_report({})["within_boundary"] is False


def test_none_in_whitelists_does_not_make_missing_fields_within_boundary():
    record = _record(allowed_ips=[None], allowed_resources=[None])
    del record["current"]["source_ip"]
    del record["current"]["resource"]
    assert bc.boundary_report(record)["within_boundary"] is False
