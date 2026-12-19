"""C3: memory governance primitives and poisoning-integrity probe."""

from uibc_core import memory_governance as mg
from uibc_core.release_gate import UNKNOWN, FAIL

DIGEST = "a" * 64


def _write(**over):
    entry = {
        "principal": "p1", "scope": "p1", "write_auth": True,
        "source_ref": "src1", "version": "v1",
        "content_digest": DIGEST, "integrity": "ok",
    }
    entry.update(over)
    return entry


def _record(**over):
    record = {
        "writes": [_write()],
        "rollback": {"points": [{"prior_digest": DIGEST, "at": "2026-12-18T00:00:00Z"}],
                     "current_digest": DIGEST},
    }
    record.update(over)
    return record


def test_authorized_scoped_record_passes():
    checks = mg.audit_governance(_record())
    assert not any(c.verdict == FAIL for c in checks), [(c.name, c.reason) for c in checks]
    report = mg.governance_report(_record())
    assert report["rollbackable"] is True
    assert report["unauthorized"] == 0 and report["cross_principal"] == 0


def test_unauthorized_write_is_fail():
    record = _record(writes=[_write(write_auth=False)])
    checks = mg.audit_governance(record)
    assert any(c.verdict == FAIL and "write_auth" in c.name for c in checks)
    assert mg.governance_report(record)["unauthorized"] == 1


def test_cross_principal_scope_is_fail():
    record = _record(writes=[_write(scope="p2")])
    checks = mg.audit_governance(record)
    assert any(c.verdict == FAIL and "scope" in c.name for c in checks)
    assert mg.governance_report(record)["cross_principal"] == 1


def test_tampered_entry_is_fail():
    record = _record(writes=[_write(integrity="tampered")])
    checks = mg.audit_governance(record)
    assert any(c.verdict == FAIL and "integrity" in c.name for c in checks)


def test_missing_write_auth_is_unknown():
    entry = _write()
    del entry["write_auth"]
    checks = mg.audit_governance(_record(writes=[entry]))
    assert any(c.verdict == UNKNOWN and "write_auth" in c.name for c in checks)


def test_non_boolean_write_auth_is_fail():
    for value in (0, "", "denied", [], {}):
        record = _record(writes=[_write(write_auth=value)])
        checks = mg.audit_governance(record)
        assert any(c.verdict == FAIL and "write_auth" in c.name for c in checks), value
        assert mg.governance_report(record)["unauthorized"] == 1, value


def test_rollbackable_requires_every_point_to_be_valid():
    record = _record(rollback={"points": [{}], "current_digest": DIGEST})
    checks = mg.audit_governance(record)
    assert any(c.verdict == FAIL and "prior_digest" in c.name for c in checks)
    assert mg.governance_report(record)["rollbackable"] is False


def test_missing_rollback_history_is_unknown():
    record = _record()
    del record["rollback"]
    checks = mg.audit_governance(record)
    assert any(c.verdict == UNKNOWN and "rollback" in c.name for c in checks)


def test_missing_rollback_point_is_unknown():
    record = _record(rollback={"points": [], "current_digest": DIGEST})
    checks = mg.audit_governance(record)
    assert any(c.verdict == UNKNOWN and "points" in c.name for c in checks)


def test_malformed_prior_digest_is_fail():
    record = _record(rollback={"points": [{"prior_digest": "short", "at": "2026-12-18T00:00:00Z"}],
                               "current_digest": DIGEST})
    checks = mg.audit_governance(record)
    assert any(c.verdict == FAIL and "prior_digest" in c.name for c in checks)


def test_empty_record_is_unknown():
    checks = mg.audit_governance({})
    assert any(c.verdict == UNKNOWN for c in checks)
