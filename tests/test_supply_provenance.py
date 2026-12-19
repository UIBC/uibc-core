"""C5: build-provenance four-tuple binding."""

from uibc_core import supply_provenance as sp
from uibc_core.release_gate import UNKNOWN, FAIL

DIGEST = "a" * 64


def _record(**over):
    record = {
        "executable_hash": DIGEST, "sbom_digest": DIGEST,
        "slsa_pointer": "slsa://v1", "supply_chain_pointer": "sc://v1",
        "builder": "builder-1",
    }
    record.update(over)
    return record


def test_full_tuple_passes():
    checks = sp.audit_provenance(_record())
    assert not any(c.verdict == FAIL for c in checks), [(c.name, c.reason) for c in checks]
    report = sp.provenance_report(_record())
    assert report["bound"] is True and report["tuple_present"] == 4


def test_missing_pointer_is_unknown():
    record = _record()
    del record["slsa_pointer"]
    checks = sp.audit_provenance(record)
    assert any(c.verdict == UNKNOWN and "slsa_pointer" in c.name for c in checks)
    assert sp.provenance_report(record)["tuple_present"] == 3


def test_malformed_digest_is_fail():
    record = _record(executable_hash="short")
    checks = sp.audit_provenance(record)
    assert any(c.verdict == FAIL and "executable_hash" in c.name for c in checks)


def test_missing_builder_is_unknown():
    record = _record()
    del record["builder"]
    checks = sp.audit_provenance(record)
    assert any(c.verdict == UNKNOWN and "builder" in c.name for c in checks)


def test_empty_record_is_unknown():
    checks = sp.audit_provenance({})
    assert any(c.verdict == UNKNOWN for c in checks)
    assert sp.provenance_report({})["bound"] is False
