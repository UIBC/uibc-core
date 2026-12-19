"""G4: statement identity, cross references, derived subject, profile status."""

from uibc_core import statement_identity as si
from uibc_core import repro_anchor as ra
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _doc(**over):
    doc = {
        "statement_id": "st-0001",
        "payload_digest": ra.digest_bytes(b"payload"),
        "cross_refs": [{"kind": "receipt", "ref": "r-0001"}],
        "derived_subject": {"subject_type": "agent", "id": "did:example:1"},
        "envelope": {"format": "cose_sign1", "profile": "scitt-common-layer/0.1"},
    }
    doc.update(over)
    return doc


def test_valid_statement_passes():
    checks = si.validate_statement(_doc())
    assert all(c.verdict == PASS for c in checks)


def test_missing_statement_id_is_unknown():
    checks = si.validate_statement(_doc(statement_id=""))
    assert any(c.verdict == UNKNOWN and "statement:id" in c.name for c in checks)


def test_bad_payload_digest_is_fail():
    checks = si.validate_statement(_doc(payload_digest="zzz"))
    assert any(c.verdict == FAIL and "payload_digest" in c.name for c in checks)


def test_bad_cross_ref_kind_is_fail():
    doc = _doc(cross_refs=[{"kind": "telepathy", "ref": "x"}])
    checks = si.validate_statement(doc)
    assert any(c.verdict == FAIL and "kind" in c.name for c in checks)


def test_bare_cose_without_profile_is_unknown():
    doc = _doc(envelope={"format": "cose_sign1"})
    checks = si.validate_statement(doc)
    assert any(c.verdict == UNKNOWN and "profile" in c.name for c in checks)


def test_derive_subject_returns_record():
    doc = _doc()
    subject = si.derive_subject(doc)
    assert subject == {"subject_type": "agent", "id": "did:example:1"}
    assert si.derive_subject(_doc(derived_subject=None)) is None


def test_subject_missing_field_is_unknown():
    doc = _doc(derived_subject={"subject_type": "", "id": "did:example:1"})
    checks = si.validate_statement(doc)
    assert any(c.verdict == UNKNOWN and "subject_type" in c.name for c in checks)


def test_arbitrary_profile_and_nonstring_identity_do_not_pass():
    doc = _doc(envelope={"format": "cose_sign1", "profile": "totally-made-up-profile"})
    checks = si.validate_statement(doc)
    assert any(c.verdict == UNKNOWN and "profile" in c.name for c in checks)

    numeric = _doc(statement_id=0, derived_subject={"subject_type": 0, "id": []})
    checks = si.validate_statement(numeric)
    assert any(c.verdict == FAIL and c.name == "statement:id" for c in checks)
    assert any(c.verdict == FAIL and c.name == "derived_subject:subject_type" for c in checks)
    assert any(c.verdict == FAIL and c.name == "derived_subject:id" for c in checks)
