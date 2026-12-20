"""G11: sponsor/principal/agent binding."""

from uibc_core import sponsor_bond as sb
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _bond(**over):
    bond = {
        "principal": {"id": "did:example:principal", "scheme": "did"},
        "sponsor": {"id": "did:example:sponsor", "scheme": "did"},
        "agent": {"id": "did:example:agent", "scheme": "did"},
        "relation": "sponsor_bonds_agent",
        "status": "active",
        "scope": ["read", "act"],
        "used_powers": ["read"],
    }
    bond["binding_digest"] = sb.compute_binding_digest(bond)
    bond.update(over)
    return bond


def test_valid_bond_passes():
    checks = sb.verify_bond(_bond())
    assert all(c.verdict == PASS for c in checks), [(c.name, c.reason) for c in checks]


def test_digest_mismatch_is_fail():
    bond = _bond(binding_digest="0" * 64)
    checks = sb.verify_bond(bond)
    assert any(c.verdict == FAIL and "digest" in c.name for c in checks)


def test_missing_party_is_unknown():
    checks = sb.verify_bond(_bond(agent=None))
    assert any(c.verdict == UNKNOWN and "agent" in c.name for c in checks)


def test_revoked_bond_needs_reference():
    checks = sb.verify_bond(_bond(status="revoked"))
    assert any(c.verdict == UNKNOWN and "revocation_ref" in c.name for c in checks)


def test_revoked_with_reference_passes():
    bond = _bond(status="revoked", revoked_at="2026-12-17T00:00:00Z",
                 revocation_ref="rev:001")
    checks = sb.verify_bond(bond)
    assert not any(c.verdict == FAIL for c in checks)
    assert not any(c.verdict == UNKNOWN and "revocation" in c.name for c in checks)


def test_overreach_is_fail():
    bond = _bond(used_powers=["admin"])
    checks = sb.verify_bond(bond)
    assert any(c.verdict == FAIL and "overreach" in c.name for c in checks)


def test_unknown_relation_is_fail():
    checks = sb.verify_bond(_bond(relation="telepathy"))
    assert any(c.verdict == FAIL and "relation" in c.name for c in checks)


def test_scheme_is_bound_and_missing_scope_cannot_hide_used_powers():
    bond = _bond()
    bond["sponsor"]["scheme"] = "https://evil.example"
    assert any(c.verdict == FAIL and "digest" in c.name for c in sb.verify_bond(bond))

    for value in (None, []):
        bond = _bond(scope=value, used_powers=["admin"])
        assert any(c.verdict == FAIL and "overreach" in c.name for c in sb.verify_bond(bond)), value

    bond = _bond(scope=None, used_powers=[["admin"]])
    assert any(c.verdict == FAIL and "used_powers" in c.name for c in sb.verify_bond(bond))
