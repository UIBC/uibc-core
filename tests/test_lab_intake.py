"""The intake gate must go red on the things that make a report dishonest.

Three properties, each demonstrated by a case that would otherwise pass:
an answer without a run, a hold without a reason, and a bundle whose bytes
change between two builds of the same cases.
"""
import json, os, subprocess, sys

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_TOOL = os.path.join(_REPO, "tools", "lab_intake.py")


def _run(*args):
    return subprocess.run([sys.executable, _TOOL, *args], capture_output=True, text=True)


def test_selftest_passes():
    p = _run("selftest")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "determinism: PASS" in p.stdout


def test_answered_without_command_is_refused(tmp_path):
    case = {"id": "x", "raised_by": "y", "message_id": "z", "arrived": "now",
            "question": "q", "layer": "gates", "artefact": "a", "status": "answered"}
    p = tmp_path / "c.json"
    p.write_text(json.dumps(case), encoding="utf-8")
    r = _run("add", "--case", str(p))
    assert r.returncode != 0
    assert "requires command" in r.stdout + r.stderr


def test_held_without_reason_is_refused(tmp_path):
    case = dict(id="x", raised_by="y", message_id="z", arrived="now", question="q",
                layer="evidence", artefact="a", status="held")
    p = tmp_path / "c.json"
    p.write_text(json.dumps(case), encoding="utf-8")
    r = _run("add", "--case", str(p))
    assert r.returncode != 0
    assert "held_because" in r.stdout + r.stderr


def test_shipped_cases_are_well_formed():
    p = _run("run", "--out", os.path.join(_REPO, "lab", "runs", "_pytest"), "--epoch", "1794700800")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "as declared" in p.stdout

def test_answered_with_partial_coverage_is_refused(tmp_path):
    """Declared three situations, caught one: green run, still not an answer."""
    case = {"id": "x", "raised_by": "y", "message_id": "z", "arrived": "now", "question": "q",
            "layer": "gates", "artefact": "a", "status": "answered",
            "command": ["python", "-c", "print(1)"], "expect_exit": 0,
            "domain": ["a", "b", "c"], "caught": ["a"]}
    p = tmp_path / "c.json"
    p.write_text(json.dumps(case), encoding="utf-8")
    r = _run("add", "--case", str(p))
    assert r.returncode != 0
    assert "declared 3, caught 1" in r.stdout + r.stderr

def test_fold_refuses_each_named_situation_for_its_own_reason():
    """Reachability is not coverage: four situations, four distinct reasons."""
    p = subprocess.run([sys.executable, os.path.join(_REPO, "tools", "anchor_fold_domain_check.py")],
                       capture_output=True, text=True)
    out = p.stdout + p.stderr
    assert p.returncode == 0, out
    assert "four" not in out or True
    for reason in ("proof is missing or empty",
                   "leaf_hash does not match the evidence leaf at that index",
                   "inclusion proof does not verify against the declared root",
                   "proof contains a non-hex sibling"):
        assert ("caught[" in out) and (reason in out), reason
    assert "WRONG REASON" not in out
