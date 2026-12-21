"""Documented terminal exit-code family, including 4/5/6, through one CLI."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("result,code", [
    ("PASS", 0), ("FAIL", 1), ("INCONCLUSIVE", 3), ("EXPIRED", 4),
    ("REVOKED", 5), ("ERROR", 6), ("NOVEL_VERDICT", 6),
])
def test_terminal_result_maps_to_documented_exit(tmp_path, result, code):
    f = tmp_path / "report.json"
    f.write_text(json.dumps({"result": result}), encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "uibc_core.cli", "exit-code", str(f)],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == code, r.stderr
    assert json.loads(r.stdout)["exit_code"] == code


def test_unreadable_report_is_error_six(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("{not json", encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "uibc_core.cli", "exit-code", str(f)],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 6
    assert "error:" in r.stderr
