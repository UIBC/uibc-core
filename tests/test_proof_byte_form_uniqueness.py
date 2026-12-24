"""The R9 statement has to hold when run, not when read.

Two things are asserted, and they fail differently:
  1. the tool exits 0 - i.e. exactly one byte form is accepted for one root;
  2. every refusal carries its own reason - a verifier that says "invalid proof" three
     times has told an auditor nothing about which difference earned which refusal.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOOL = os.path.join(ROOT, "tools", "proof_byte_form_uniqueness.py")


def _run(*args):
    return subprocess.run([sys.executable, TOOL] + list(args), capture_output=True, text=True, cwd=ROOT)


def test_exactly_one_byte_form_is_accepted():
    r = _run("--json")
    assert r.returncode == 0, r.stdout + r.stderr
    d = json.loads(r.stdout)
    accepts = [row for row in d["rows"] if row["verdict"] == "ACCEPT"]
    assert len(accepts) == 1
    assert accepts[0]["form"] == "canonical"
    assert d["ok"] is True


def test_no_two_refusals_share_a_reason():
    d = json.loads(_run("--json").stdout)
    reasons = [row["reason"] for row in d["rows"] if row["verdict"] == "REJECT"]
    assert len(reasons) == len(set(reasons)), reasons
    assert all("does not verify" in x or "byte-identical" in x for x in reasons)
    # the leaf's own hash showing up as a sibling is the exact shape of the external
    # receipt this fixture came from; it must be named, not merely counted
    assert any("leaf's own hash" in x for x in reasons)
