"""#756: the thing OpenTimestamps attests must survive a rerun.

Wall-clock timestamps, durations, tail text and interpreter-specific command
paths are observation details; they remain in the raw receipt but do not move
the canonical digest. A measured value moving must move it.
"""

import copy
import json
import os
import sys

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import outsider_rerun  # noqa: E402


def _receipt(**over):
    receipt = {
        "_type": "https://in-toto.io/Statement/v1",
        "predicateType": "https://github.com/UIBC/uibc-core/attestation/outsider-rerun/v0.1",
        "generated_at": "2026-12-19T19:00:00Z",
        "tree_sha256": "a" * 64,
        "files_hashed": 1234,
        "content_sha256": "b" * 64,
        "content_lf_sha256": "c" * 64,
        "steps": [
            {"step": "gate", "cmd": sys.executable + " tools/mutation_gate.py",
             "rc": 0, "ok": True, "seconds": 0.2, "tail": "0 failed in 0.20s",
             "stdout_sha256": "d" * 64},
            {"step": "tests", "cmd": sys.executable + " -m pytest -q",
             "rc": 0, "ok": True, "seconds": 2.6, "tail": "45 passed in 2.5s",
             "stdout_sha256": "e" * 64},
        ],
        "ok": True,
    }
    receipt.update(over)
    return receipt


def _digest(tmp_path, name, receipt):
    path = tmp_path / name
    path.write_text(json.dumps(receipt), encoding="utf-8")
    return outsider_rerun.receipt_digest(str(path))


def test_same_tree_consecutive_runs_have_the_same_canonical_digest(tmp_path):
    first = _receipt()
    second = copy.deepcopy(first)
    second["generated_at"] = "2026-12-19T19:15:30Z"
    second["steps"][0].update(seconds=0.3, tail="0 failed in 0.31s",
                              cmd="/other/interpreter/python tools/mutation_gate.py")
    second["steps"][1].update(seconds=2.9, tail="45 passed in 2.9s")
    assert first != second               # the raw receipts really differ
    assert outsider_rerun.canonical_receipt(first) != first  # normalised copy, original intact
    assert _digest(tmp_path, "a.json", first) == _digest(tmp_path, "b.json", second)


def test_canonical_digest_changes_when_measured_content_changes(tmp_path):
    receipt = _receipt()
    base = _digest(tmp_path, "base.json", receipt)
    for change in ({"tree_sha256": "f" * 64},
                   {"content_lf_sha256": "0" * 64}):
        other = copy.deepcopy(receipt)
        other.update(change)
        assert _digest(tmp_path, "kind.json", other) != base
    other = copy.deepcopy(receipt)
    other["steps"][1]["stdout_sha256"] = "0" * 64
    assert _digest(tmp_path, "stdout.json", other) != base
    other = copy.deepcopy(receipt)
    other["steps"][1]["rc"] = 1
    other["steps"][1]["ok"] = False
    assert _digest(tmp_path, "rc.json", other) != base


def test_canonical_receipt_only_keeps_the_four_step_fields():
    stable = outsider_rerun.canonical_receipt(_receipt())
    assert stable["generated_at"] == ""
    assert stable["tree_sha256"] == "a" * 64
    for step in stable["steps"]:
        assert set(step) == {"step", "rc", "ok", "stdout_sha256"}
