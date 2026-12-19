"""C10: authority lifecycle state machine."""

from uibc_core import authority_lifecycle as al
from uibc_core.release_gate import UNKNOWN, FAIL


def test_activation_to_delegation_valid():
    record = {"authority_id": "au1", "state": "delegation", "prior_state": "activation"}
    checks = al.audit_transition(record)
    assert not any(c.verdict == FAIL for c in checks)
    assert al.lifecycle_report(record)["transition_valid"] is True


def test_illegal_transition_is_fail():
    record = {"authority_id": "au1", "state": "activation", "prior_state": "delegation"}
    checks = al.audit_transition(record)
    assert any(c.verdict == FAIL and "transition" in c.name for c in checks)
    assert al.lifecycle_report(record)["transition_valid"] is False


def test_revocation_is_terminal():
    record = {"authority_id": "au1", "state": "delegation", "prior_state": "revocation"}
    checks = al.audit_transition(record)
    assert any(c.verdict == FAIL and "transition" in c.name for c in checks)


def test_unknown_state_is_fail():
    record = {"authority_id": "au1", "state": "ghost", "prior_state": "activation"}
    checks = al.audit_transition(record)
    assert any(c.verdict == FAIL and "state" in c.name for c in checks)


def test_empty_record_is_unknown():
    checks = al.audit_transition({})
    assert any(c.verdict == UNKNOWN for c in checks)
    assert al.lifecycle_report({})["transition_valid"] is False


def test_transition_report_requires_authority_id():
    from uibc_core import authority_lifecycle as al
    record = {"state": "delegation", "prior_state": "activation"}
    assert al.lifecycle_report(record)["transition_valid"] is False
