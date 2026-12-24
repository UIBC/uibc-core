"""Three rules had sentences; this checks that each now has a fixture that can tell the
rule from its absence. The distinction under test is not "does the code run" but "do the
conforming arm and the variant arm disagree" - a fixture where both agree measures nothing.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOOL = os.path.join(ROOT, "tools", "encoding_ambiguity_fixtures.py")


def _json():
    r = subprocess.run([sys.executable, TOOL, "--json"], capture_output=True, text=True,
                       cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout)


def test_all_three_cases_are_discriminating():
    d = _json()
    assert d["ok"] is True
    # P9, R5, closure and the closure fourth case (C4, more than one accepted encoding).
    # The set is asserted rather than counted so that dropping a case cannot hide.
    assert {c["case"].split()[0] for c in d["results"]} == {"P9", "R5", "closure", "C4"}
    for c in d["results"]:
        assert c["ok"] is True, c


def test_p9_variant_is_the_one_that_reports_presence():
    d = _json()
    pit = [c for c in d["results"] if c["case"].startswith("P9")][0]
    outcomes = {r["arm"].split()[0]: r["outcome"] for r in pit["rows"]}
    assert outcomes["conforming"] == "NOT_EVALUABLE"
    assert outcomes["variant"] == "HELD_BY"


def test_r5_length_only_compare_is_wrong_on_equal_length_states():
    d = _json()
    scb = [c for c in d["results"] if c["case"].startswith("R5")][0]
    assert scb["detail"]["len_a"] == scb["detail"]["len_b"]
    assert scb["detail"]["sha_a"] != scb["detail"]["sha_b"]
    rows = {r["arm"]: r["outcome"] for r in scb["rows"]}
    assert rows["variant (lengths compared)"] == "equal"
    assert rows["conforming (same encoding, other state)"] == "different"


def test_closure_opens_on_a_named_encoding_the_artefact_fails():
    d = _json()
    cl = [c for c in d["results"] if c["case"].startswith("closure")][0]
    rows = {r["arm"]: r["outcome"] for r in cl["rows"]}
    assert rows["record names an encoding the artefact fails"].startswith("open")
    assert rows["record names the encoding that verifies"] == "closed"
