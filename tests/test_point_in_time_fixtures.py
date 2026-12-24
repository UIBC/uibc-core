"""Eight point-in-time rules, eight fixtures, each judged by whether its two arms disagree."""
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOOL = os.path.join(ROOT, "tools", "point_in_time_fixtures.py")


def doc():
    r = subprocess.run([sys.executable, TOOL, "--json"], capture_output=True, text=True,
                       cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout)


def test_eight_cases_all_discriminating():
    d = doc()
    assert d["ok"] is True
    assert [c["case"].split()[0] for c in d["results"]] == ["P%d" % i for i in range(1, 9)]
    for c in d["results"]:
        assert len({r["outcome"] for r in c["rows"]}) >= 2, c


def test_p4_before_the_anchor_is_held_by():
    c = doc()["results"][3]
    assert c["rows"][0]["outcome"] == "HELD_BY"


def test_p8_same_entry_two_anchors_two_answers():
    c = [x for x in doc()["results"] if x["case"].startswith("P8")][0]
    outcomes = [r["outcome"] for r in c["rows"][:2]]
    assert outcomes == ["HELD_BY", "ABSENT_AT_T"]


def test_p5_missing_input_outranks_a_failing_verdict():
    c = [x for x in doc()["results"] if x["case"].startswith("P5")][0]
    assert c["rows"][0]["outcome"].startswith("NOT_EVALUABLE")
    assert c["rows"][1]["outcome"] == "FAIL"
