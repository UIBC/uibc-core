"""C6: action receipt bundle (intent/decision/result)."""

from uibc_core import action_receipt as ar
from uibc_core.release_gate import UNKNOWN, FAIL

DIGEST = "a" * 64


def _receipt(**over):
    receipt = {
        "receipt_id": "rc1",
        "intent": {"action_ref": "act1", "policy_ref": "pol1", "approver": "u1"},
        "decision": {"policy_id": "pol1", "verdict": "permit"},
        "result": {"observed_ref": "obs1", "outcome": "recorded"},
        "parent_receipts": ["rc0"],
        "payload_digest": DIGEST,
        "overreach": [],
    }
    receipt.update(over)
    return receipt


def test_full_receipt_passes():
    checks = ar.audit_receipt(_receipt())
    assert not any(c.verdict == FAIL for c in checks), [(c.name, c.reason) for c in checks]
    assert ar.receipt_report(_receipt())["sections_bound"] is True


def test_empty_sealed_section_is_fail():
    receipt = _receipt()
    receipt["decision"] = {}
    checks = ar.audit_receipt(receipt)
    assert any(c.verdict == FAIL and "decision" in c.name for c in checks)


def test_malformed_overreach_and_nonlist_parents_fail_and_report_not_bound():
    for value in ("action_safe", ["ACTION_SAFE"], [123]):
        receipt = _receipt(overreach=value)
        checks = ar.audit_receipt(receipt)
        assert any(c.verdict == FAIL and "overreach" in c.name for c in checks), value
        assert ar.receipt_report(receipt)["sections_bound"] is False

    receipt = _receipt(parent_receipts="not-a-list")
    assert any(c.verdict == FAIL and "parents" in c.name for c in ar.audit_receipt(receipt))
    assert ar.receipt_report(receipt)["sections_bound"] is False


def test_overreach_is_fail():
    receipt = _receipt(overreach=["action_correct", "external_effect_succeeded"])
    checks = ar.audit_receipt(receipt)
    assert any(c.verdict == FAIL and "overreach" in c.name for c in checks)
    assert ar.receipt_report(receipt)["overreach"]


def test_missing_section_is_unknown():
    receipt = _receipt()
    del receipt["result"]
    checks = ar.audit_receipt(receipt)
    assert any(c.verdict == UNKNOWN and "result" in c.name for c in checks)


def test_malformed_digest_is_fail():
    receipt = _receipt(payload_digest="short")
    checks = ar.audit_receipt(receipt)
    assert any(c.verdict == FAIL and "digest" in c.name for c in checks)


def test_empty_receipt_is_unknown():
    checks = ar.audit_receipt({})
    assert any(c.verdict == UNKNOWN for c in checks)
    assert ar.receipt_report({})["sections_bound"] is False
