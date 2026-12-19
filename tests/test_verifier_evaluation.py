"""C7: verifier-side evaluation discipline."""

from uibc_core import verifier_evaluation as ve
from uibc_core.release_gate import UNKNOWN, FAIL


def _record(**over):
    record = {
        "inputs": [{"name": "scope", "source": "grant", "state": "fresh"}],
        "now_ref": "2026-12-18T23:59:59Z",
        "unparseable": [],
        "now_from_judged": False,
    }
    record.update(over)
    return record


def test_clean_evaluation_is_evaluable():
    report = ve.evaluation_report(_record())
    assert report["evaluable"] is True
    checks = ve.audit_evaluation(_record())
    assert not any(c.verdict == FAIL for c in checks)


def test_stale_input_blocks():
    record = _record(inputs=[{"name": "scope", "source": "grant", "state": "stale"}])
    checks = ve.audit_evaluation(record)
    assert any(c.verdict == UNKNOWN and "state" in c.name for c in checks)
    assert ve.evaluation_report(record)["blocking_inputs"] == 1
    assert ve.evaluation_report(record)["evaluable"] is False


def test_dropped_unparseable_is_fail():
    record = _record(unparseable=[{"name": "entry", "action": "drop"}])
    checks = ve.audit_evaluation(record)
    assert any(c.verdict == FAIL and "action" in c.name for c in checks)
    assert ve.evaluation_report(record)["dropped_unparseable"] == 1


def test_now_from_judged_is_fail():
    record = _record(now_from_judged=True)
    checks = ve.audit_evaluation(record)
    assert any(c.verdict == FAIL and "now_ref" in c.name for c in checks)
    assert ve.evaluation_report(record)["evaluable"] is False


def test_missing_now_ref_is_unknown():
    record = _record()
    del record["now_ref"]
    checks = ve.audit_evaluation(record)
    assert any(c.verdict == UNKNOWN and "now_ref" in c.name for c in checks)


def test_empty_record_is_unknown():
    checks = ve.audit_evaluation({})
    assert any(c.verdict == UNKNOWN for c in checks)
    assert ve.evaluation_report({})["evaluable"] is False


def test_malformed_or_missing_inputs_are_not_evaluable():
    for record in (
        _record(inputs=[]),
        _record(inputs=["garbage"]),
        _record(inputs=[{"name": "scope", "state": "fresh"}]),
        _record(unparseable=[{"name": "entry", "action": "block"}]),
        _record(now_from_judged=1),
        _record(now_from_judged="false"),
    ):
        assert ve.evaluation_report(record)["evaluable"] is False, record
