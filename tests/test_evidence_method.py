"""G7: evidence-method annotation gates self vs outsider, inspection vs runtime."""

from uibc_core import evidence_method as em
from uibc_core.release_gate import UNKNOWN, FAIL


def _verdicts(checks):
    return {c.name: c.verdict for c in checks}


def test_outsider_run_named_is_eligible():
    record = {"method": "outsider_run", "runner_id": "unrelated-third-party-01"}
    checks = em.validate(record)
    assert all(c.verdict != FAIL for c in checks)
    report = em.report(record)
    assert report["eligible_for_outsider_claim"] is True
    assert report["runtime_channel"] is True


def test_self_run_is_not_outsider_eligible():
    record = {"method": "self_run", "runner_id": "self"}
    report = em.report(record)
    assert report["eligible_for_outsider_claim"] is False
    assert "same-author" in report["limitations"][0]


def test_source_inspection_is_not_runtime():
    record = {"method": "source_inspection", "source_ref": "pin:ed672a27"}
    report = em.report(record)
    assert report["runtime_channel"] is False
    assert "inspection" in report["limitations"][0]


def test_blank_method_is_unknown():
    checks = em.validate({})
    assert any(c.verdict == UNKNOWN and c.name == "method:vocabulary" for c in checks)


def test_unknown_method_is_fail():
    checks = em.validate({"method": "mind_reading"})
    assert any(c.verdict == FAIL and c.name == "method:vocabulary" for c in checks)


def test_self_run_cannot_claim_outsider():
    checks = em.validate({"method": "self_run", "runner_id": "self",
                          "claims_outsider": True})
    assert any(c.verdict == FAIL and "outsider" in c.name for c in checks)


def test_outsider_without_runner_is_unknown():
    checks = em.validate({"method": "outsider_run"})
    assert any(c.verdict == UNKNOWN for c in checks)


def test_required_field_missing_is_unknown():
    checks = em.validate({"method": "harness_run"})
    assert any(c.verdict == UNKNOWN and "run_command" in c.name for c in checks)


def test_whitespace_runner_is_not_outsider_eligible_and_unhashable_method_is_safe():
    blank = {"method": "outsider_run", "runner_id": "   ", "claims_outsider": True}
    assert any(c.verdict == UNKNOWN and "runner_id" in c.name for c in em.validate(blank))
    assert em.report(blank)["eligible_for_outsider_claim"] is False
    assert em.report({"method": []})["method_known"] is False
    assert any(c.verdict == UNKNOWN for c in em.validate({"method": "outsider_run", "runner_id": 0}))
