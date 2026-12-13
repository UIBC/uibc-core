"""A sequence that nobody can run twice is a sequence nobody can check."""
import json
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from uibc_core import reseal as R  # noqa: E402

PY = sys.executable


def _write(name, text):
    return {"name": name, "run": [PY, "-c",
                                  "import pathlib,sys;pathlib.Path(sys.argv[1]).write_text(sys.argv[2],"
                                  "encoding='utf-8',newline='\\n')", name, text]}


def _append(name):
    return {"name": name, "run": [PY, "-c",
                                 "import pathlib;open(pathlib.Path('out.txt'),'a').write('x\\n')"]}


def test_a_stable_pair_converges_and_names_its_artifacts(tmp_path):
    steps = [_write("out.txt", "one\n"), _write("second.txt", "two\n")]
    first, after_first = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    second, after_second = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    assert R.moved(after_first, after_second) == []
    doc = R.receipt_doc(first, [], after_second, steps)
    assert doc["converged"] is True
    assert sorted(doc["artifacts"]) == ["out.txt", "second.txt"]


def test_a_producer_that_appends_every_run_is_caught(tmp_path):
    steps = [_write("seed.txt", "s\n"), _append("out.txt")]
    first, after_first = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    second, after_second = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    drift = R.moved(after_first, after_second)
    assert drift == ["out.txt"]
    doc = R.receipt_doc(first, drift, after_second, steps)
    doc["converged"] = False
    assert any("did not converge" in p for p in R.receipt_problems(str(tmp_path), doc))


def test_a_failing_step_stops_the_pass_and_is_named(tmp_path):
    steps = [_write("out.txt", "one\n"),
             {"name": "boom", "run": [PY, "-c", "raise SystemExit(3)"]},
             _write("never.txt", "no\n")]
    done, _ = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    assert [d["name"] for d in done] == ["out.txt", "boom"]
    assert done[-1]["rc"] == 3
    assert not (tmp_path / "never.txt").exists()


def test_a_receipt_that_names_bytes_that_moved_is_a_problem(tmp_path):
    steps = [_write("out.txt", "one\n")]
    first, after = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    doc = R.receipt_doc(first, [], after, steps)
    assert R.receipt_problems(str(tmp_path), doc) == []
    (tmp_path / "out.txt").write_text("edited\n", encoding="utf-8")
    problems = R.receipt_problems(str(tmp_path), doc)
    assert any("the tree has" in p for p in problems), problems


def test_a_receipt_that_names_a_missing_file_is_a_problem(tmp_path):
    steps = [_write("out.txt", "one\n")]
    first, after = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    doc = R.receipt_doc(first, [], after, steps)
    os.remove(str(tmp_path / "out.txt"))
    assert any("not on the tree" in p for p in R.receipt_problems(str(tmp_path), doc))


def test_a_volatile_file_is_not_counted_as_drift(tmp_path):
    """The benchmark stamps its own clock; that is declared, not hidden."""
    vol = tmp_path / "tools" / "out"
    vol.mkdir(parents=True)
    steps = [{"name": "bench", "run": [PY, "-c",
                                      "import pathlib,time;"
                                      "pathlib.Path('tools/out/mutation_benchmark.json')"
                                      ".write_text(str(time.time()),encoding='utf-8')"]}]
    first, after_first = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    assert first[0]["wrote"] == []
    _, after_second = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    assert R.moved(after_first, after_second) == []


def test_the_repository_receipt_matches_this_tree():
    path = os.path.join(_ROOT, *R.RECEIPT.split("/"))
    if not os.path.exists(path):
        import pytest
        pytest.skip("no reseal receipt in this tree yet")
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    assert R.receipt_problems(_ROOT, doc) == []
    assert doc["converged"] is True