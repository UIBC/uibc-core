"""A sequence that nobody can run twice is a sequence nobody can check."""
import json
import os
import shutil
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


def _sealed(doc):
    """A receipt that also carries the rebuild results, as a real run does."""
    doc["proved"] = [n for n in doc["order"]]
    doc["not_proved"] = {}
    return doc


def test_a_stable_pair_converges_and_names_its_artifacts(tmp_path):
    steps = [_write("out.txt", "one\n"), _write("second.txt", "two\n")]
    first, after_first = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    second, after_second = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    assert R.moved(after_first, after_second) == []
    doc = _sealed(R.receipt_doc(first, [], after_second, steps))
    assert doc["converged"] is True
    assert sorted(doc["artifacts"]) == ["out.txt", "second.txt"]


def test_a_producer_that_appends_every_run_is_caught(tmp_path):
    steps = [_write("seed.txt", "s\n"), _append("out.txt")]
    first, after_first = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    second, after_second = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    drift = R.moved(after_first, after_second)
    assert drift == ["out.txt"]
    doc = _sealed(R.receipt_doc(first, drift, after_second, steps))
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
    doc = _sealed(R.receipt_doc(first, [], after, steps))
    assert R.receipt_problems(str(tmp_path), doc) == []
    (tmp_path / "out.txt").write_text("edited\n", encoding="utf-8")
    problems = R.receipt_problems(str(tmp_path), doc)
    assert any("the tree has" in p for p in problems), problems


def test_a_receipt_that_names_a_missing_file_is_a_problem(tmp_path):
    steps = [_write("out.txt", "one\n")]
    first, after = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    doc = _sealed(R.receipt_doc(first, [], after, steps))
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


def test_a_step_rebuilds_its_declared_output_byte_for_byte(tmp_path):
    (tmp_path / "src.txt").write_text("one\n", encoding="utf-8")
    steps = [{"name": "gen", "writes": ["out.txt"],
              "run": [PY, "-c",
                      "import pathlib;"
                      "pathlib.Path('out.txt').write_bytes(pathlib.Path('src.txt').read_bytes())"]}]
    R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    proved, refused = R.prove_steps(str(tmp_path), steps, log=lambda *_: None)
    assert proved == ["gen"] and refused == {}
    assert (tmp_path / "out.txt").read_text(encoding="utf-8") == "one\n"


def test_a_step_that_reads_its_own_output_fails_the_wipe(tmp_path):
    """The cheat a diff-based check cannot see: the output is already there, so
    the step has nothing to do. Made to run alone, it produces nothing at all."""
    steps = [{"name": "noop", "writes": ["out.txt"],
              "run": [PY, "-c", "pass"]}]
    (tmp_path / "out.txt").write_text("one\n", encoding="utf-8")
    proved, refused = R.prove_steps(str(tmp_path), steps, log=lambda *_: None)
    assert proved == [] and refused == {}
    # and the tree is handed back whole, not with a hole where the file was
    assert (tmp_path / "out.txt").read_text(encoding="utf-8") == "one\n"


def test_a_step_that_writes_an_undeclared_file_is_named(tmp_path):
    steps = [{"name": "sloppy", "writes": ["out.txt"],
              "run": [PY, "-c",
                      "import pathlib;"
                      "pathlib.Path('out.txt').write_text('a\\n',encoding='utf-8');"
                      "open('also.txt','a').write('b\\n')"]}]
    done, _ = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    assert "also.txt" in done[0]["wrote"]
    proved, _ = R.prove_steps(str(tmp_path), steps, log=lambda *_: None)
    assert proved == []


def test_a_step_that_cannot_recreate_its_output_is_named_and_the_tree_is_whole(tmp_path):
    steps = [{"name": "gone", "writes": ["out.txt"],
              "run": [PY, "-c", "raise SystemExit(0)"]}]
    (tmp_path / "out.txt").write_text("keep me\n", encoding="utf-8")
    proved, _ = R.prove_steps(str(tmp_path), steps, log=lambda *_: None)
    assert proved == []
    assert (tmp_path / "out.txt").read_text(encoding="utf-8") == "keep me\n"


def test_an_excused_step_is_recorded_with_its_reason(tmp_path):
    steps = [{"name": "appendonly", "writes": ["log.txt"], "no_wipe": "history is the value",
              "run": [PY, "-c", "raise SystemExit(0)"]}]
    proved, refused = R.prove_steps(str(tmp_path), steps, log=lambda *_: None)
    assert proved == []
    assert refused == {"appendonly": "history is the value"}


def test_a_killed_wipe_can_be_put_back(tmp_path):
    """The wipe is the one step that can leave a hole; the pointer closes it."""
    step = {"name": "gen", "writes": ["out.txt", "sub/deep.txt"],
            "run": [PY, "-c", "raise SystemExit(0)"]}
    (tmp_path / "sub").mkdir()
    (tmp_path / "out.txt").write_text("one\n", encoding="utf-8")
    (tmp_path / "sub" / "deep.txt").write_text("two\n", encoding="utf-8")
    stash = os.path.join(str(tmp_path), "_stash")
    os.makedirs(stash)
    for rel in step["writes"]:
        full = os.path.join(str(tmp_path), *rel.split("/"))
        shutil.move(full, os.path.join(stash, rel.replace("/", "__")))
    with open(R.POINTER, "w", encoding="utf-8") as fh:
        json.dump({"root": str(tmp_path), "stash": stash}, fh)
    restored = R.recover_orphaned_stash(str(tmp_path), log=lambda *_: None)
    assert sorted(restored) == ["out.txt", "sub/deep.txt"]
    assert (tmp_path / "out.txt").read_text(encoding="utf-8") == "one\n"
    assert (tmp_path / "sub" / "deep.txt").read_text(encoding="utf-8") == "two\n"
    assert not os.path.exists(R.POINTER)


def test_a_receipt_without_a_proof_section_is_a_problem(tmp_path):
    steps = [_write("out.txt", "one\n")]
    first, after = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    doc = _sealed(R.receipt_doc(first, [], after, steps))
    doc["proved"] = []
    assert any("neither rebuilt" in p for p in R.receipt_problems(str(tmp_path), doc))


def test_an_excuse_without_a_reason_is_a_problem(tmp_path):
    steps = [_write("out.txt", "one\n")]
    first, after = R.run_pass(str(tmp_path), steps, log=lambda *_: None)
    doc = R.receipt_doc(first, [], after, steps)
    doc["proved"], doc["not_proved"] = [], {"out.txt": "  "}
    assert any("excused without a reason" in p for p in R.receipt_problems(str(tmp_path), doc))


def test_no_named_artefact_carries_windows_line_endings():
    """git stores and checks out LF (`.gitattributes`); a receipt computed over a
    CRLF working copy names bytes no checkout can have. Round 66 hit exactly that
    on the transparency log: `receipt names ... as f334bafc1def, the tree has
    ee913644dfa4`."""
    path = os.path.join(_ROOT, *R.RECEIPT.split("/"))
    if not os.path.exists(path):
        import pytest
        pytest.skip("no reseal receipt in this tree yet")
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    bad = []
    for rel in sorted(doc.get("artifacts") or {}):
        full = os.path.join(_ROOT, *rel.split("/"))
        with open(full, "rb") as fh:
            if b"\r\n" in fh.read():
                bad.append(rel)
    assert bad == []


def test_the_repository_receipt_matches_this_tree():
    path = os.path.join(_ROOT, *R.RECEIPT.split("/"))
    if not os.path.exists(path):
        import pytest
        pytest.skip("no reseal receipt in this tree yet")
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    assert R.receipt_problems(_ROOT, doc) == []
    assert doc["converged"] is True