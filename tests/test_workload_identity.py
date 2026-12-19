"""G3: SPIFFE/SVID workload identity adapter."""

from uibc_core import workload_identity as wi


def test_valid_svid_is_inconclusive_with_record():
    verdict, record = wi.classify_svid("spiffe://trust.example.org/agent/01")
    assert verdict == "INCONCLUSIVE"
    assert record["trust_domain"] == "trust.example.org"
    assert record["path"] == "/agent/01"


def test_non_spiffe_is_unsupported():
    verdict, record = wi.classify_svid("did:key:abc")
    assert verdict == "UNSUPPORTED"
    assert record == {}


def test_malformed_spiffe_is_invalid():
    for bad in ("spiffe://", "spiffe:///agent", "spiffe://trust/ ", "spiffe://trust/"):
        verdict, record = wi.classify_svid(bad)
        assert verdict == "INVALID", bad


def test_parse_none_for_unsupported():
    assert wi.parse_svid("https://example.org") is None


def test_parse_svid_path():
    parsed = wi.parse_svid("spiffe://td/workload/x")
    assert parsed == {"trust_domain": "td", "path": "/workload/x"}
