"""C4: execution-record hash chain and Principal Link digest."""

from uibc_core import execution_chain as ec
from uibc_core.release_gate import UNKNOWN, FAIL

DIGEST = "a" * 64


def _record(rid, prev_ref, **over):
    record = {
        "record_id": rid, "subject": "p1", "principal_link": DIGEST,
        "prev_ref": prev_ref, "action_ref": "a" + rid, "content_digest": DIGEST,
    }
    record.update(over)
    return record


def test_valid_chain_passes():
    records = [_record("r1", "root"), _record("r2", "r1")]
    checks = ec.check_chain(records)
    assert not any(c.verdict == FAIL for c in checks), [(c.name, c.reason) for c in checks]
    assert ec.chain_report(records)["continuous"] is True


def test_broken_link_is_fail():
    records = [_record("r1", "root"), _record("r2", "rX")]
    checks = ec.check_chain(records)
    assert any(c.verdict == FAIL and "prev_ref" in c.name for c in checks)
    assert ec.chain_report(records)["continuous"] is False


def test_duplicate_id_is_fail():
    records = [_record("r1", "root"), _record("r1", "r1")]
    checks = ec.check_chain(records)
    assert any(c.verdict == FAIL and "duplicate" in c.name for c in checks)


def test_missing_principal_link_is_fail():
    records = [_record("r1", "root", principal_link="short")]
    checks = ec.check_chain(records)
    assert any(c.verdict == FAIL and "principal_link" in c.name for c in checks)


def test_missing_subject_is_unknown():
    records = [_record("r1", "root", subject="")]
    checks = ec.check_chain(records)
    assert any(c.verdict == UNKNOWN and "subject" in c.name for c in checks)


def test_genesis_non_root_is_fail():
    records = [_record("r1", "r0")]
    checks = ec.check_chain(records)
    assert any(c.verdict == FAIL and "prev_ref" in c.name for c in checks)


def test_empty_chain_is_unknown():
    checks = ec.check_chain([])
    assert any(c.verdict == UNKNOWN for c in checks)


def test_empty_or_nonobject_chain_is_not_ordered():
    assert ec.chain_report([{}, {}])["continuous"] is False
    assert ec.chain_report([None])["continuous"] is False
    assert any(c.verdict == FAIL for c in ec.check_chain([{}, {}]))
    bad = _record("r1", "root")
    bad["record_id"] = []
    assert any(c.verdict == UNKNOWN for c in ec.check_chain([bad]))
