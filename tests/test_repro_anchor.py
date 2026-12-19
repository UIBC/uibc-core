"""G8: commit-level reproducibility anchor and drift reconciliation."""

from uibc_core import repro_anchor as ra
from uibc_core.release_gate import PASS, UNKNOWN, FAIL


def _digest(text: str) -> str:
    return ra.digest_bytes(text.encode("utf-8"))


def test_digest_is_stable_sha256():
    d1 = ra.digest_obj({"a": 1, "b": [2, 3]})
    d2 = ra.digest_obj({"b": [2, 3], "a": 1})
    assert d1 == d2
    assert ra.is_sha256_hex(d1)


def test_valid_anchor_passes():
    anchor = {
        "commit_ref": "a" * 40,
        "run_command": "python -m pytest tests/ -q",
        "input_digest": _digest("input"),
        "output_digest": _digest("output"),
        "artifact_digest": _digest("artifact"),
        "runner_id": "outsider-01",
    }
    checks = ra.anchor_checks(anchor)
    assert all(c.verdict == PASS for c in checks)


def test_missing_command_is_unknown():
    anchor = {"commit_ref": "a" * 40}
    checks = ra.anchor_checks(anchor)
    assert any(c.verdict == UNKNOWN and "run_command" in c.name for c in checks)


def test_malformed_digest_is_fail():
    anchor = {
        "commit_ref": "a" * 40,
        "run_command": "x",
        "input_digest": "not-a-digest",
        "output_digest": _digest("o"),
        "artifact_digest": _digest("a"),
        "runner_id": "r",
    }
    checks = ra.anchor_checks(anchor)
    assert any(c.verdict == FAIL and "input_digest" in c.name for c in checks)


def test_repro_match_pass():
    digest = _digest("same")
    anchor = {"input_digest": digest, "output_digest": digest,
              "artifact_digest": digest, "commit_ref": "b" * 40,
              "run_command": "python run.py", "runner_id": "runner-01"}
    actual = {"input_digest": digest, "output_digest": digest,
              "artifact_digest": digest, "commit_ref": "b" * 40}
    checks = ra.check_repro(anchor, actual)
    assert all(c.verdict == PASS for c in checks)


def test_repro_rejects_malformed_commit_and_missing_command_or_runner():
    digest = _digest("same")
    anchor = {"input_digest": digest, "output_digest": digest,
              "artifact_digest": digest, "commit_ref": "not-a-commit"}
    actual = {"input_digest": digest, "output_digest": digest,
              "artifact_digest": digest, "commit_ref": "not-a-commit"}
    checks = ra.check_repro(anchor, actual)
    assert any(c.verdict == FAIL and c.name == "repro:commit" for c in checks)
    assert any(c.verdict == UNKNOWN and c.name == "repro:run_command" for c in checks)
    assert any(c.verdict == UNKNOWN and c.name == "repro:runner_id" for c in checks)


def test_repro_drift_is_fail():
    anchor = {"input_digest": _digest("recorded")}
    actual = {"input_digest": _digest("recomputed-different")}
    checks = ra.check_repro(anchor, actual)
    assert any(c.verdict == FAIL and "input" in c.name for c in checks)


def test_repro_without_actual_is_unknown():
    anchor = {"input_digest": _digest("recorded")}
    checks = ra.check_repro(anchor, {})
    assert any(c.verdict == UNKNOWN for c in checks)


def test_commit_shape_accepts_sha256_prefix():
    anchor = {"commit_ref": "sha256:" + "c" * 64, "run_command": "x",
             "input_digest": _digest("i"), "output_digest": _digest("o"),
             "artifact_digest": _digest("a"), "runner_id": "r"}
    checks = ra.anchor_checks(anchor)
    assert not any(c.verdict == FAIL for c in checks)
