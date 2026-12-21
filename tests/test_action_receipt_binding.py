"""Strict action-receipt payload binding (JCS over intent/decision/result)."""

from __future__ import annotations

from uibc_core import action_receipt as ar
from uibc_core.release_gate import FAIL


def _receipt():
    r = {
        "receipt_id": "rc-strict",
        "intent": {"action_ref": "act1", "policy_ref": "pol1", "approver": "human:u1"},
        "decision": {"policy_id": "pol1", "verdict": "permit"},
        "result": {"observed_ref": "obs1", "outcome": "recorded"},
        "parent_receipts": [],
        "overreach": [],
    }
    r["payload_digest"] = ar.payload_digest(r)
    return r


def test_payload_digest_is_deterministic_and_ignores_envelope_fields():
    a = _receipt()
    b = _receipt()
    b["receipt_id"] = "different-id"
    b["parent_receipts"] = ["rc-parent"]
    b["overreach"] = ["action_safe"]  # overreach is checked separately, not payload
    assert ar.payload_digest(a) == ar.payload_digest(b)
    assert len(ar.payload_digest(a)) == 64


def test_strict_digest_passes_when_sections_match():
    r = _receipt()
    assert ar.receipt_report(r, strict_digest=True)["digest_bound"] is True
    assert not any(c.verdict == FAIL for c in ar.audit_receipt(r, strict_digest=True))


def test_strict_digest_fails_after_result_tamper_even_if_old_digest_kept():
    r = _receipt()
    r["result"]["outcome"] = "reported-success"
    checks = ar.audit_receipt(r, strict_digest=True)
    assert any(c.name == "receipt:digest_binding" and c.verdict == FAIL for c in checks)
    report = ar.receipt_report(r, strict_digest=True)
    assert report["sections_bound"] is False
    assert report["digest_bound"] is False


def test_default_mode_remains_structural_for_backward_compatibility():
    r = _receipt()
    r["result"]["outcome"] = "changed-without-rehash"
    # Default keeps its old shape-only contract; strict mode is opt-in.
    assert not any(c.name == "receipt:digest_binding" for c in ar.audit_receipt(r))
    assert ar.receipt_report(r)["digest_bound"] is False
    assert ar.receipt_report(r, strict_digest=True)["digest_bound"] is False
