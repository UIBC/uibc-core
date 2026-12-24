"""Seven verdict-record rules had no fixture. Each case here must show its two arms landing
on different outcomes; a case whose arms agree is decoration and the tool itself reports FAIL.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOOL = os.path.join(ROOT, "tools", "verdict_record_fixtures.py")
RULES = ("R1", "R2", "R3", "R4", "R5", "R7", "R8")


def doc():
    r = subprocess.run([sys.executable, TOOL, "--json"], capture_output=True, text=True,
                       cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout)


def test_every_case_is_discriminating():
    d = doc()
    assert d["ok"] is True
    assert len(d["results"]) == 7
    for c in d["results"]:
        assert c["ok"] is True, c
        assert len({r["outcome"] for r in c["rows"]}) >= 2, c["case"]


def test_all_seven_rules_are_present():
    names = {c["case"].split()[0] for c in doc()["results"]}
    assert names == set(RULES), names


def test_r5_mutant_is_killed_by_order_not_by_luck():
    """The mutant is 'last observation wins'. On fail-then-pass it answers pass while the
    rule answers fail; on pass-then-fail it would answer fail and agree, which is why the
    fixture is built in the order that exposes it."""
    c = [x for x in doc()["results"] if x["case"].startswith("R5")][0]
    rows = {r["arm"]: r["outcome"] for r in c["rows"]}
    assert rows["conforming (one pass, one fail)"].startswith("FAIL")
    assert rows["variant (last observation wins)"] == "PASS"


def test_r3_distinguishes_a_missing_code_from_an_out_of_set_code():
    c = [x for x in doc()["results"] if x["case"].startswith("R3")][0]
    rows = {r["arm"]: r["outcome"] for r in c["rows"]}
    assert rows["conforming (no code)"] != rows["conforming (invented code)"]
    assert "closed_set" in rows["conforming (invented code)"]
