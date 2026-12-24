"""R1-R4 of the state-comparison draft: four cases, each must separate its two arms."""
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOOL = os.path.join(ROOT, "tools", "scitt_comparison_fixtures.py")
ENC = os.path.join(ROOT, "tools", "encoding_ambiguity_fixtures.py")


def doc(path=TOOL):
    r = subprocess.run([sys.executable, path, "--json"], capture_output=True, text=True,
                       cwd=ROOT, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout)


def test_four_cases_discriminating():
    d = doc()
    assert d["ok"] is True
    assert [c["case"].split()[0] for c in d["results"]] == ["R1", "R2", "R3", "R4"]
    for c in d["results"]:
        assert len({r["outcome"] for r in c["rows"]}) >= 2, c


def test_r2_stale_is_unresolved_not_verified():
    c = doc()["results"][1]
    assert c["rows"][0]["outcome"].startswith("unresolved")


def test_r4_equal_bytes_on_different_targets_is_not_equality():
    c = doc()["results"][3]
    rows = {r["arm"]: r["outcome"] for r in c["rows"]}
    assert rows["conforming (same bytes, different target)"].startswith("not_evaluated")
    assert rows["variant (digest comparison only)"] == "equal"


def test_c4_multiple_accepted_encodings_leave_the_event_open():
    """Three encodings of one proof verify (lowercase hex, uppercase hex, raw bytes), so a
    closure record naming one of them is true and still not a closure."""
    d = doc(ENC)
    c = [x for x in d["results"] if x["case"].startswith("C4")][0]
    assert len(c["detail"]["accepted"]) == 3, c["detail"]
    assert c["rows"][0]["outcome"].startswith("open")
    assert c["rows"][2]["outcome"] == "closed"
    assert c["ok"] is True
