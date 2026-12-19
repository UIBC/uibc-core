"""C1: authorization-type attestation claim validation."""

from uibc_core import auth_type
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _claim(**over):
    claim = {"type": "human", "subject": "p1", "channels": ["tls", "mcp"]}
    claim.update(over)
    return claim


def test_human_claim_passes():
    checks = auth_type.validate_claim(_claim())
    assert not any(c.verdict == FAIL for c in checks), [(c.name, c.reason) for c in checks]
    assert any(c.verdict == PASS and c.name == "claim:type" for c in checks)
    assert any(c.verdict == PASS and c.name == "claim:subject" for c in checks)


def test_ai_instance_claim_passes():
    checks = auth_type.validate_claim(_claim(type="ai-instance"))
    assert any(c.verdict == PASS and c.name == "claim:type" for c in checks)


def test_unknown_type_is_fail():
    checks = auth_type.validate_claim(_claim(type="robot"))
    assert any(c.verdict == FAIL and "type" in c.name for c in checks)


def test_missing_type_is_unknown():
    claim = _claim()
    del claim["type"]
    checks = auth_type.validate_claim(claim)
    assert any(c.verdict == UNKNOWN and "type" in c.name for c in checks)


def test_unknown_channel_is_fail():
    checks = auth_type.validate_claim(_claim(channels=["mcp", "carrier-pigeon"]))
    assert any(c.verdict == FAIL and "channels" in c.name for c in checks)


def test_content_author_overreach_is_fail():
    checks = auth_type.validate_claim(_claim(asserts_content_author=True))
    assert any(c.verdict == FAIL and "scope" in c.name for c in checks)


def test_model_behavior_overreach_is_fail():
    checks = auth_type.validate_claim(_claim(asserts_model_behavior=True))
    assert any(c.verdict == FAIL and "scope" in c.name for c in checks)


def test_empty_record_is_unknown():
    checks = auth_type.validate_claim({})
    assert any(c.verdict == UNKNOWN for c in checks)


def test_report_fields():
    report = auth_type.auth_type_report(_claim(type="ai-instance", asserts_model_behavior=True))
    assert report["type"] == "ai-instance"
    assert report["overreach"] is True


def test_truthy_non_bool_overreach_flags_are_reported():
    from uibc_core import auth_type as at
    assert at.auth_type_report({"asserts_content_author": 1})["overreach"] is True
    assert at.auth_type_report({"asserts_model_behavior": "true"})["overreach"] is True
    assert at.auth_type_report({"asserts_content_author": False, "asserts_model_behavior": False})["overreach"] is False
