"""CLI exposure for authority_age: PASS 0 / FAIL 1 / INCONCLUSIVE or error 3."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def _record(**over):
    r = {
        "validation_at": "2026-11-24T09:00:00Z",
        "decision_at": "2026-11-24T09:00:00Z",
        "answers": {"mandate": "2026-11-24T08:00:00Z"},
        "bounds": {"mandate": 7200},
    }
    r.update(over)
    return r


def _run(tmp_path, record):
    p = tmp_path / "age.json"
    p.write_text(json.dumps(record), encoding="utf-8")
    return subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-authority-age", str(p)],
                          cwd=HERE, capture_output=True, text=True, encoding="utf-8")


def test_cli_pass(tmp_path):
    r = _run(tmp_path, _record())
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["state"] == "PASS"
    assert out["schema"] == "uibc-authority-age/1"


def test_cli_fail_when_fresh_at_T_but_stale_at_A(tmp_path):
    r = _run(tmp_path, _record(decision_at="2026-11-24T11:00:00Z"))
    assert r.returncode == 1, r.stderr
    out = json.loads(r.stdout)
    assert out["state"] == "FAIL"
    assert out["answer_checks"][0]["age_seconds"] == 10800.0


def test_cli_unanswered_link_is_inconclusive_not_pass(tmp_path):
    r = _run(tmp_path, _record(answers={"mandate": None}))
    assert r.returncode == 3, r.stderr
    assert json.loads(r.stdout)["state"] == "INCONCLUSIVE"
    # malformed/missing input also gives 3 with a reason on stderr
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-authority-age", str(bad)],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3
    assert "error:" in r.stderr
