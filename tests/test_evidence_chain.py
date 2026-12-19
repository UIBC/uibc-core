"""C11: cross-artifact evidence chain composition seam."""

from uibc_core import evidence_chain as ec
from uibc_core.release_gate import UNKNOWN, FAIL

DIGEST = "a" * 64


def _artifact(kind, ref, prev_ref):
    return {"kind": kind, "digest": DIGEST, "ref": ref, "prev_ref": prev_ref}


def test_valid_chain_passes():
    artifacts = [
        _artifact("identity_attestation", "e1", "root"),
        _artifact("delegation_receipt", "e2", "e1"),
    ]
    checks = ec.audit_chain(artifacts)
    assert not any(c.verdict == FAIL for c in checks), [(c.name, c.reason) for c in checks]
    assert ec.chain_report(artifacts)["ordered"] is True


def test_broken_link_is_fail():
    artifacts = [
        _artifact("identity_attestation", "e1", "root"),
        _artifact("delegation_receipt", "e2", "e9"),
    ]
    checks = ec.audit_chain(artifacts)
    assert any(c.verdict == FAIL and "prev_ref" in c.name for c in checks)
    assert ec.chain_report(artifacts)["ordered"] is False


def test_unknown_kind_is_fail():
    artifacts = [_artifact("mystery", "e1", "root")]
    checks = ec.audit_chain(artifacts)
    assert any(c.verdict == FAIL and "kind" in c.name for c in checks)


def test_empty_chain_is_unknown():
    checks = ec.audit_chain([])
    assert any(c.verdict == UNKNOWN for c in checks)
    assert ec.chain_report({})["ordered"] is False


def test_empty_or_nonobject_chain_is_not_ordered():
    assert ec.chain_report([{}, {}])["ordered"] is False
    assert ec.chain_report([None])["ordered"] is False
    assert any(c.verdict == FAIL for c in ec.audit_chain([{}, {}]))
