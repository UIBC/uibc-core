"""G5: RATS model admission and runtime binding."""

from uibc_core import rats_admission as rats
from uibc_core import repro_anchor as ra
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _record(**over):
    d_in = ra.digest_bytes(b"base-model")
    d_out = ra.digest_bytes(b"adapted-model")
    record = {
        "model_ref": "model:base-01",
        "transformation": [{"input_digest": d_in, "output_digest": d_out}],
        "measured_components": ["runtime-llm", "adapter"],
        "runtime_binding": {"runtime_identity": "workload:proc-01", "execution_digest": d_out},
        "endorsement": {"endorser": "lab:endorser-01", "reference_digest": d_in},
        "appraisal_policy": "policy:v1",
        "freshness": {"issued_at": "2026-12-18T00:00:00Z", "nonce": "n-001"},
    }
    record.update(over)
    return record


def test_valid_admission_passes():
    checks = rats.audit_admission(_record())
    assert all(c.verdict == PASS for c in checks), [(c.name, c.reason) for c in checks]


def test_missing_model_ref_is_unknown():
    checks = rats.audit_admission(_record(model_ref=None))
    assert any(c.verdict == UNKNOWN and "model_ref" in c.name for c in checks)


def test_transformation_chain_break_is_fail():
    d_in = ra.digest_bytes(b"a")
    d_mid = ra.digest_bytes(b"b")
    d_out = ra.digest_bytes(b"c")
    record = _record(transformation=[
        {"input_digest": d_in, "output_digest": d_mid},
        {"input_digest": d_out, "output_digest": d_out},  # mismatch: should be d_mid
    ])
    checks = rats.audit_admission(record)
    assert any(c.verdict == FAIL and "chain" in c.name for c in checks)


def test_missing_runtime_binding_is_unknown():
    checks = rats.audit_admission(_record(runtime_binding=None))
    assert any(c.verdict == UNKNOWN and "runtime_binding" in c.name for c in checks)


def test_missing_endorsement_is_unknown():
    checks = rats.audit_admission(_record(endorsement=None))
    assert any(c.verdict == UNKNOWN and "endorsement" in c.name for c in checks)


def test_binding_digest_is_stable():
    d1 = rats.binding_digest("m", "w", "e" * 64)
    d2 = rats.binding_digest("m", "w", "e" * 64)
    assert d1 == d2 and ra.is_sha256_hex(d1)


def test_missing_transformation_and_bad_stage_digests_are_not_pass():
    assert any(c.verdict == UNKNOWN for c in rats.audit_admission(_record(transformation=None)))
    assert any(c.verdict == FAIL for c in rats.audit_admission(_record(transformation=[])))
    broken = _record(transformation=[
        {"input_digest": "not-a-digest", "output_digest": None},
        {"input_digest": "", "output_digest": ra.digest_bytes(b"out")},
    ])
    checks = rats.audit_admission(broken)
    assert any(c.verdict == FAIL and "input" in c.name for c in checks)
    assert any(c.verdict in (FAIL, UNKNOWN) and ":chain" in c.name for c in checks)
    assert not any(c.verdict == PASS and c.name == "transformation[1]:chain" for c in checks)
    assert rats.binding_digest("a\x1fb", "c", "d") != rats.binding_digest("a", "b\x1fc", "d")
