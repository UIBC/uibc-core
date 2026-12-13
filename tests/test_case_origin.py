# -*- coding: utf-8 -*-
"""A case that changes after the fact has to stop matching its own origin row."""
import json
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from uibc_core import case_origin as co  # noqa: E402


def _tree(tmp_path):
    case = tmp_path / "conformance" / "cases" / "01-a-case"
    (case / "evidence").mkdir(parents=True)
    (case / "manifest.json").write_text('{"a": 1}\n', encoding="utf-8")
    (case / "evidence" / "one.txt").write_text("hello\n", encoding="utf-8")
    gen = tmp_path / "tools" / "make_case.py"
    gen.parent.mkdir()
    gen.write_text("print('built')\n", encoding="utf-8")
    return tmp_path


def _ledger(root, **over):
    digest, _ = co.manifest(str(root), "01-a-case")
    row = {"kind": "authored", "machine": "local nt",
           "recorded": "2026-12-13", "digest": digest}
    row.update(over)
    return {"schema": co.SCHEMA, "cases": {"01-a-case": row}}


def test_a_ledger_that_still_describes_the_case_has_no_problems(tmp_path):
    root = _tree(tmp_path)
    assert co.origin_problems(str(root), _ledger(root)) == []


def test_editing_a_case_after_the_fact_is_caught(tmp_path):
    root = _tree(tmp_path)
    ledger = _ledger(root)
    (root / "conformance" / "cases" / "01-a-case" / "evidence" / "one.txt").write_text(
        "hello!\n", encoding="utf-8")
    problems = co.origin_problems(str(root), ledger)
    assert any("changed after its origin was recorded" in p for p in problems), problems


def test_a_case_with_no_row_is_named(tmp_path):
    root = _tree(tmp_path)
    ledger = {"schema": co.SCHEMA, "cases": {}}
    problems = co.origin_problems(str(root), ledger)
    assert any("no origin row" in p for p in problems), problems


def test_a_row_for_a_case_that_is_gone_is_named(tmp_path):
    root = _tree(tmp_path)
    ledger = _ledger(root)
    ledger["cases"]["99-vanished"] = dict(ledger["cases"]["01-a-case"])
    problems = co.origin_problems(str(root), ledger)
    assert any("not on the tree" in p for p in problems), problems


def test_generated_says_which_generator_and_it_must_not_have_changed(tmp_path):
    root = _tree(tmp_path)
    gen = root / "tools" / "make_case.py"
    ledger = _ledger(root, kind="generated", generator="tools/make_case.py",
                     generator_sha256=co._sha256_file(str(gen)))
    assert co.origin_problems(str(root), ledger) == []
    gen.write_text("print('built differently')\n", encoding="utf-8")
    problems = co.origin_problems(str(root), ledger)
    assert any("generator" in p and "changed" in p for p in problems), problems


def test_an_unknown_machine_is_counted_not_invented(tmp_path):
    root = _tree(tmp_path)
    reading = co.read(str(root), _ledger(root, machine=co.UNKNOWN_MACHINE))
    assert reading["unknown_before_rule"] == 1
    assert reading["digest_verified"] == 1
    assert reading["kind_counts"]["authored"] == 1


def test_the_host_label_says_ci_or_local(monkeypatch):
    assert co.host_label({}).startswith("local ")
    assert co.host_label({"GITHUB_ACTIONS": "true", "RUNNER_OS": "Linux"}) == \
        "github-actions linux"


def test_the_shipped_ledger_covers_every_case_on_this_tree():
    ledger = json.load(open(os.path.join(_ROOT, co.LEDGER), encoding="utf-8"))
    assert co.origin_problems(_ROOT, ledger) == []
    reading = co.read(_ROOT, ledger)
    assert reading["cases"] == reading["rows"] == reading["digest_verified"]

def test_rewriting_a_case_cannot_launder_the_edit(tmp_path):
    root = _tree(tmp_path)
    first = _ledger(root)
    prev = first["cases"]["01-a-case"]
    digest, _ = co.manifest(str(root), "01-a-case")
    same = co.bump(prev, digest, "2026-12-20")
    assert same == {"recorded": prev["recorded"], "revisions": 1}
    (root / "conformance" / "cases" / "01-a-case" / "manifest.json").write_text(
        '{"a": 2}\n', encoding="utf-8")
    moved, _ = co.manifest(str(root), "01-a-case")
    after = co.bump(prev, moved, "2026-12-20")
    assert after == {"recorded": "2026-12-20", "revisions": 2}
