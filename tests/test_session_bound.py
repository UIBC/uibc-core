"""C2: session-bound acceptance profile invariant."""

from uibc_core import session_bound as sb
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _record(**over):
    record = {
        "grant": {"subject": "p1", "session": "s1", "audience": "aud1"},
        "holder_key": {"subject": "p1", "session": "s1", "proof": "proof1"},
        "session": {"id": "s1", "audience": "aud1"},
        "freshness": {"nonce": "n1", "replay": False},
        "attestation": {"subject": "p1", "result": "verified"},
        "policy": {"audience": "aud1", "required": ["x"]},
    }
    record.update(over)
    return record


def test_consistent_record_passes():
    checks = sb.check_session_binding(_record())
    assert all(c.verdict == PASS for c in checks), [(c.name, c.reason) for c in checks]
    assert sb.binding_report(_record())["bound"] is True


def test_subject_mismatch_is_fail():
    record = _record()
    record["holder_key"]["subject"] = "p2"
    checks = sb.check_session_binding(record)
    assert any(c.verdict == FAIL and "subject" in c.name for c in checks)
    assert sb.binding_report(record)["bound"] is False


def test_session_mismatch_is_fail():
    record = _record()
    record["session"]["id"] = "s2"
    checks = sb.check_session_binding(record)
    assert any(c.verdict == FAIL and "session" in c.name for c in checks)


def test_audience_mismatch_is_fail():
    record = _record()
    record["policy"]["audience"] = "aud2"
    checks = sb.check_session_binding(record)
    assert any(c.verdict == FAIL and "audience" in c.name for c in checks)


def test_replay_is_fail():
    record = _record()
    record["freshness"]["replay"] = True
    checks = sb.check_session_binding(record)
    assert any(c.verdict == FAIL and "freshness" in c.name for c in checks)


def test_missing_holder_proof_is_unknown():
    record = _record()
    del record["holder_key"]["proof"]
    checks = sb.check_session_binding(record)
    assert any(c.verdict == UNKNOWN and "holder-proof" in c.name for c in checks)


def test_attestation_absent_is_unknown():
    record = _record()
    record["attestation"] = {}
    checks = sb.check_session_binding(record)
    assert any(c.verdict == UNKNOWN and "attestation" in c.name for c in checks)


def test_attestation_invalid_is_fail():
    record = _record()
    record["attestation"]["result"] = "invalid"
    checks = sb.check_session_binding(record)
    assert any(c.verdict == FAIL and "attestation" in c.name for c in checks)


def test_empty_record_is_unknown():
    checks = sb.check_session_binding({})
    assert any(c.verdict == UNKNOWN for c in checks)
    assert sb.binding_report({})["bound"] is False


def test_empty_ids_and_non_boolean_replay_are_not_bound():
    sparse = {"holder_key": {"proof": "x"}, "attestation": {"result": "verified"}}
    assert sb.binding_report(sparse)["bound"] is False

    record = _record()
    record["freshness"]["replay"] = 1
    record["freshness"]["nonce"] = ""
    checks = sb.check_session_binding(record)
    assert any(c.verdict == FAIL and "freshness" in c.name for c in checks)
    assert sb.binding_report(record)["bound"] is False
