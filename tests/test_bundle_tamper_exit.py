"""bundle_tamper_check must fail closed when the corpus has a problem.

It used to print BUNDLE TAMPER PROBLEM (for example when Node was not on PATH:
0/11 rejected) and still return 0, so `reseal.py --run` accepted the step as green.
The existing test_portability test catches the text; these cover the exit status.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _module():
    path = ROOT / "tools" / "bundle_tamper_check.py"
    spec = importlib.util.spec_from_file_location("bundle_tamper_check_for_test", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PROBLEM = {"state": "PROBLEM", "cases": 14, "detected_by_every_reader": 0,
           "reject_expected": 11, "accepted_by_every_reader": 0,
           "accept_expected": 3, "problems": [{"case": "digest-flipped"}]}
OK = {"state": "OK", "cases": 14, "detected_by_every_reader": 11,
      "reject_expected": 11, "accepted_by_every_reader": 3, "accept_expected": 3,
      "problems": []}


def _root(tmp_path: Path) -> Path:
    (tmp_path / "docs").mkdir()
    # check() reads both before and after build(); a fake build leaves them equal.
    (tmp_path / "docs" / "bundle-tamper.json").write_text("{}", encoding="utf-8")
    (tmp_path / "docs" / "BUNDLE-TAMPER.md").write_text("", encoding="utf-8")
    return tmp_path


def test_a_problem_summary_is_a_nonzero_exit_in_both_modes(tmp_path, monkeypatch):
    mod = _module()
    monkeypatch.setattr(mod, "build", lambda root: {"summary": PROBLEM})
    root = _root(tmp_path)
    assert mod.main(["--check", "--root", str(root)]) == 1
    assert mod.main(["--write", "--root", str(root)]) == 1


def test_an_ok_summary_still_exits_zero(tmp_path, monkeypatch):
    mod = _module()
    monkeypatch.setattr(mod, "build", lambda root: {"summary": OK})
    root = _root(tmp_path)
    assert mod.main(["--check", "--root", str(root)]) == 0
