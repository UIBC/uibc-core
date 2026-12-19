"""G13: multi-dimensional transparent statement vector and projection."""

from uibc_core import statement_vector as sv
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _vector(**over):
    vec = {
        "statement_id": "st-001",
        "dimensions": {
            "build_provenance": {"source": "repo:src"},
            "runtime_chain": {"events": ["e1"]},
            "endorsement": {"endorser": "lab:01"},
            "witnesses": {"attesters": ["w1", "w2"], "quorum": 2},
        },
        "projection": {"corim": ["build_provenance", "endorsement"], "ear": ["runtime_chain"]},
    }
    vec.update(over)
    return vec


def test_valid_vector_passes():
    checks = sv.audit_vector(_vector())
    assert all(c.verdict == PASS for c in checks), [(c.name, c.reason) for c in checks]


def test_missing_required_dimension_is_unknown():
    vec = _vector(dimensions={"build_provenance": {"source": "x"}})
    checks = sv.audit_vector(vec)
    assert any(c.verdict == UNKNOWN and "runtime_chain" in c.name for c in checks)


def test_phantom_projection_is_fail():
    vec = _vector(projection={"corim": ["nonexistent_dim"]})
    checks = sv.audit_vector(vec)
    assert any(c.verdict == FAIL and "phantom" in c.name for c in checks)


def test_attesters_below_quorum_is_fail():
    vec = _vector(dimensions={**_vector()["dimensions"],
                              "witnesses": {"attesters": ["w1"], "quorum": 2}})
    checks = sv.audit_vector(vec)
    assert any(c.verdict == FAIL and "quorum" in c.name for c in checks)


def test_duplicate_attester_is_fail():
    vec = _vector(dimensions={**_vector()["dimensions"],
                              "witnesses": {"attesters": ["w1", "w1"], "quorum": 2}})
    checks = sv.audit_vector(vec)
    assert any(c.verdict == FAIL and "attesters" in c.name for c in checks)


def test_missing_statement_id_is_unknown():
    checks = sv.audit_vector(_vector(statement_id=""))
    assert any(c.verdict == UNKNOWN and "statement_id" in c.name for c in checks)


def test_missing_quorum_and_malformed_projection_do_not_pass():
    base = _vector()
    for witnesses in ({}, {"attesters": ["w1"]}, {"attesters": ["w1"], "quorum": "2"},
                      {"attesters": ["w1"], "quorum": 0}, {"attesters": [], "quorum": 1}):
        dims = {**base["dimensions"], "witnesses": witnesses}
        checks = sv.audit_vector(_vector(dimensions=dims))
        assert any(c.verdict in (FAIL, UNKNOWN) and
                   ("quorum" in c.name or "attesters" in c.name) for c in checks), witnesses

    checks = sv.audit_vector(_vector(projection={"corim": [123]}))
    assert any(c.verdict == FAIL and "refs" in c.name for c in checks)
    assert not any(c.verdict == PASS and c.name == "projection:corim" for c in checks)
