"""Passport trace is a read-only composer, and must never upgrade a reader.

Every positive here is built from the repository's own example package, a
delegation record signed at test time with the package's Ed25519, a local
authority-at-dispatch record and a linked receipt chain.  Negative controls
cover the ways a composer could accidentally turn partial evidence green:
missing required segments, structural-only segments, tampered delegated
authority, tampered dispatched bytes and a broken receipt link.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

import pytest

from uibc_core import passport_trace as pt

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASE = os.path.join(HERE, "examples", "passport-trace")


def _case(tmp_path):
    target = tmp_path / "case"
    shutil.copytree(CASE, target)
    return target


def _manifest(case):
    return json.loads((case / "passport-trace.json").read_text(encoding="utf-8"))


def _write_manifest(case, manifest):
    (case / "passport-trace.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n",
    )


def _run_cli(case, *, as_json=True):
    cmd = [sys.executable, "-m", "uibc_core.cli", "passport-trace", str(case)]
    if as_json:
        cmd.append("--json")
    return subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding="utf-8")


def test_positive_example_is_verified_where_verified_and_inconclusive_overall():
    report = pt.trace_case(CASE)
    assert report["result"] == "INCONCLUSIVE"
    seg = report["segments"]
    assert seg["package"]["status"] == "VERIFIED"
    assert seg["package"]["data"]["result_scope"] == "unanchored"
    assert seg["delegation"]["status"] == "VERIFIED"
    assert seg["authority_multisig"]["status"] == "VERIFIED"
    assert seg["authority_multisig"]["data"]["valid_signers"] == 2
    assert seg["authority_at_dispatch"]["status"] == "STRUCTURAL_ONLY"
    assert seg["action_receipt"]["status"] == "STRUCTURAL_ONLY"
    assert seg["action_receipt"]["data"]["digest_bound"] is True
    assert seg["receipt_chain"]["status"] == "STRUCTURAL_ONLY"
    assert pt.exit_code(report) == 3


def test_required_subset_of_verified_segments_passes(tmp_path):
    case = _case(tmp_path)
    manifest = _manifest(case)
    manifest["required"] = ["package", "delegation", "authority_multisig"]
    _write_manifest(case, manifest)
    report = pt.trace_case(str(case))
    assert report["result"] == "PASS", report
    assert pt.exit_code(report) == 0
    # optional structural segments are still shown, and still not upgraded
    assert report["segments"]["authority_at_dispatch"]["status"] == "STRUCTURAL_ONLY"
    assert report["segments"]["receipt_chain"]["status"] == "STRUCTURAL_ONLY"


def test_structural_only_never_satisfies_a_required_segment(tmp_path):
    case = _case(tmp_path)
    manifest = _manifest(case)
    manifest["required"] = ["authority_at_dispatch", "receipt_chain"]
    _write_manifest(case, manifest)
    report = pt.trace_case(str(case))
    assert report["segments"]["authority_at_dispatch"]["status"] == "STRUCTURAL_ONLY"
    assert report["segments"]["receipt_chain"]["status"] == "STRUCTURAL_ONLY"
    assert report["result"] == "INCONCLUSIVE"


def test_missing_required_segment_is_inconclusive(tmp_path):
    case = _case(tmp_path)
    manifest = _manifest(case)
    manifest["required"] = ["package", "delegation", "authority_at_dispatch", "receipt_chain"]
    manifest.pop("receipt_chain")
    _write_manifest(case, manifest)
    report = pt.trace_case(str(case))
    assert report["segments"]["receipt_chain"]["status"] == "ABSENT"
    assert report["result"] == "INCONCLUSIVE"


def test_tampered_delegation_is_fail(tmp_path):
    case = _case(tmp_path)
    p = case / "delegation.json"
    record = json.loads(p.read_text(encoding="utf-8"))
    record["chain"][0]["body"]["maxDepth"] = 9
    p.write_text(json.dumps(record), encoding="utf-8")
    report = pt.trace_case(str(case))
    assert report["segments"]["delegation"]["status"] == "FAIL"
    assert report["result"] == "FAIL"
    assert pt.exit_code(report) == 1


def test_tampered_action_receipt_digest_is_fail(tmp_path):
    case = _case(tmp_path)
    p = case / "action_receipt.json"
    receipt = json.loads(p.read_text(encoding="utf-8"))
    receipt["result"]["outcome"] = "reported-success-without-rehash"
    p.write_text(json.dumps(receipt), encoding="utf-8")
    report = pt.trace_case(str(case))
    assert report["segments"]["action_receipt"]["status"] == "FAIL"
    assert report["result"] == "FAIL"
    assert pt.exit_code(report) == 1


def test_tampered_multisig_action_is_fail(tmp_path):
    case = _case(tmp_path)
    p = case / "authority_multisig.json"
    record = json.loads(p.read_text(encoding="utf-8"))
    record["action"]["target"] = "attacker-controlled"
    p.write_text(json.dumps(record), encoding="utf-8")
    report = pt.trace_case(str(case))
    assert report["segments"]["authority_multisig"]["status"] == "FAIL"
    assert report["result"] == "FAIL"
    assert pt.exit_code(report) == 1


def test_action_receipt_missing_required_is_inconclusive(tmp_path):
    case = _case(tmp_path)
    manifest = _manifest(case)
    manifest["required"] = ["action_receipt"]
    manifest.pop("action_receipt")
    _write_manifest(case, manifest)
    report = pt.trace_case(str(case))
    assert report["segments"]["action_receipt"]["status"] == "ABSENT"
    assert report["result"] == "INCONCLUSIVE"


def test_tampered_dispatched_bytes_is_fail(tmp_path):
    case = _case(tmp_path)
    (case / "dispatch" / "dispatched.bin").write_bytes(b"different body\n")
    report = pt.trace_case(str(case))
    assert report["segments"]["authority_at_dispatch"]["status"] == "FAIL"
    assert report["result"] == "FAIL"


def test_broken_receipt_link_is_fail(tmp_path):
    case = _case(tmp_path)
    p = case / "chain.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["receipts"][1]["previous_receipt_hash"] = "a" * 64
    p.write_text(json.dumps(doc), encoding="utf-8")
    report = pt.trace_case(str(case))
    assert report["segments"]["receipt_chain"]["status"] == "FAIL"
    assert report["result"] == "FAIL"


def test_bad_manifest_is_an_input_error(tmp_path):
    case = _case(tmp_path)
    manifest = _manifest(case)
    manifest["schema"] = "not-the-trace-schema"
    _write_manifest(case, manifest)
    with pytest.raises(pt.TraceInputError):
        pt.trace_case(str(case))


def test_cli_exit_codes_and_human_output(tmp_path):
    # default positive example is INCONCLUSIVE -> 3
    r = _run_cli(CASE, as_json=False)
    assert r.returncode == 3, (r.stdout, r.stderr)
    assert "RESULT INCONCLUSIVE" in r.stdout
    assert "STRUCTURAL_ONLY" in r.stdout
    # make required segments verified -> PASS -> 0
    case = _case(tmp_path)
    manifest = _manifest(case)
    manifest["required"] = ["package", "delegation", "authority_multisig"]
    _write_manifest(case, manifest)
    r = _run_cli(case, as_json=False)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert "RESULT PASS" in r.stdout
    # broken manifest -> 2
    _write_manifest(case, {"schema": "wrong"})
    r = _run_cli(case)
    assert r.returncode == 2
    assert "error:" in r.stderr


def test_path_escape_is_refused(tmp_path):
    case = _case(tmp_path)
    manifest = _manifest(case)
    manifest["delegation"] = "../outside.json"
    _write_manifest(case, manifest)
    report = pt.trace_case(str(case))
    assert report["segments"]["delegation"]["status"] == "ERROR"
    assert report["result"] == "FAIL"
