"""The bench has to be able to contradict its input, and to say when it cannot measure.

Three assertions, each of which fails for a different reason:

  1. an external submission whose claim matches the measurement ends AGREEMENT;
  2. a claim that the artefact does not support ends DISAGREEMENT - a bench that cannot
     produce this outcome is a rubber stamp;
  3. the disagreement is not a boolean: the row that earned it carries a value for both
     the claimed and the measured side.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOOL = os.path.join(ROOT, "tools", "lab_external_case.py")
SUBS = os.path.join(ROOT, "lab", "external")


def _run(name):
    return subprocess.run([sys.executable, TOOL, "run", "--submission",
                           os.path.join(SUBS, name)],
                          capture_output=True, text=True, cwd=ROOT, timeout=300)


def _result(name):
    p = os.path.join(ROOT, "lab", "runs")
    for day in sorted(os.listdir(p), reverse=True):
        f = os.path.join(p, day, "external", name, "result.json")
        if os.path.exists(f):
            return json.load(open(f, encoding="utf-8"))
    raise AssertionError("no result for %s" % name)


def test_agreement_when_claim_matches_measurement():
    r = _run("nti-receipt-layers.json")
    assert r.returncode == 0, r.stdout + r.stderr
    d = _result("nti-receipt-layers")
    assert d["verdict"] == "AGREEMENT", d


def test_disagreement_when_the_artefact_admits_two_proof_forms():
    r = _run("nti-receipt-byte-form-control.json")
    assert r.returncode == 1, r.stdout + r.stderr   # a disagreement is not a clean exit
    d = _result("nti-receipt-byte-form-control")
    assert d["verdict"] == "DISAGREEMENT", d
    assert d["control"] is True, "a control must be labelled as one, not passed off as a submission"


def test_disagreement_keeps_both_numbers():
    d = _result("nti-receipt-byte-form-control")
    filled = [i for i in d["items"] if i["label"] == "measured_fail"]
    assert filled, d["items"]
    for item in filled:
        assert item["claimed"] not in (None, "-"), item
        assert item["measured"] not in (None, "-"), item
    proof = [i for i in d["items"] if i["item"] == "proof_forms_folding_to_root"][0]
    assert proof["claimed"] == 1 and proof["measured"] == 2, proof
