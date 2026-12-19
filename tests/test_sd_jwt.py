"""G1: SD-JWT selective-disclosure presentation."""

from uibc_core import sd_jwt as sd
from uibc_core import repro_anchor as ra
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _presentation(**over):
    pres = {
        "issuer": "did:example:iss",
        "holder": "did:example:holder",
        "issued_at": "2026-12-18T00:00:00Z",
        "disclosures": [
            {"digest": ra.digest_bytes(b"role"), "claim": "role", "value": "agent"},
            {"digest": ra.digest_bytes(b"team"), "claim": "team", "value": "ops"},
        ],
        "key_binding": {"holder_key_digest": ra.digest_bytes(b"hk")},
    }
    pres.update(over)
    return pres


def test_valid_presentation_passes():
    checks = sd.validate_presentation(_presentation())
    assert all(c.verdict == PASS for c in checks), [(c.name, c.reason) for c in checks]


def test_missing_issuer_is_unknown():
    checks = sd.validate_presentation(_presentation(issuer=""))
    assert any(c.verdict == UNKNOWN and "issuer" in c.name for c in checks)


def test_duplicate_claim_is_fail():
    pres = _presentation(disclosures=[
        {"digest": ra.digest_bytes(b"a"), "claim": "role", "value": "x"},
        {"digest": ra.digest_bytes(b"b"), "claim": "role", "value": "y"},
    ])
    checks = sd.validate_presentation(pres)
    assert any(c.verdict == FAIL and "claim" in c.name for c in checks)


def test_malformed_digest_is_fail():
    pres = _presentation(disclosures=[
        {"digest": "zzz", "claim": "role", "value": "x"},
    ])
    checks = sd.validate_presentation(pres)
    assert any(c.verdict == FAIL and "digest" in c.name for c in checks)


def test_duplicate_digest_is_fail():
    d = ra.digest_bytes(b"same")
    pres = _presentation(disclosures=[
        {"digest": d, "claim": "role", "value": "x"},
        {"digest": d, "claim": "team", "value": "y"},
    ])
    checks = sd.validate_presentation(pres)
    assert any(c.verdict == FAIL and "digest" in c.name for c in checks)
