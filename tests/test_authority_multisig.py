"""Offline m-of-n independent-signature authorization."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from uibc_core import authority_multisig as am
from uibc_core import ed25519

HERE = Path(__file__).resolve().parent.parent
SEEDS = {n: hashlib.sha256(("uibc-multisig-" + n).encode()).digest() for n in "ABCD"}
KEYS = {n: ed25519.publickey(SEEDS[n]).hex() for n in "ABCD"}


def _record(threshold=2, signers="AB", authorized="ABC"):
    policy = {"policyId": "release-gate-2026-12", "threshold": threshold,
              "authorizedKeys": [KEYS[n] for n in authorized]}
    r = {"schema": am.SCHEMA, "action": {"tool": "deploy", "target": "prod", "digest": "sha256:" + "1" * 64},
         "policy": policy, "approvals": []}
    msg = am.signing_message(r)
    for n in signers:
        sig = ed25519.sign(SEEDS[n], msg)
        r["approvals"].append({"key": KEYS[n], "signature": base64.b64encode(sig).decode("ascii")})
    return r


def test_2_of_3_valid_distinct_signatures_pass():
    out = am.verify_multisig(_record())
    assert out["result"] == "PASS", out
    assert out["valid_signers"] == 2 and out["threshold"] == 2
    assert out["reasons"] == []


def test_duplicate_signer_cannot_reach_threshold():
    r = _record(threshold=3, signers="AA", authorized="ABC")
    out = am.verify_multisig(r)
    assert out["result"] == "FAIL"
    assert any(x.startswith("duplicate_signer:") for x in out["reasons"])
    assert any(x.startswith("threshold_not_met:") for x in out["reasons"])


def test_unauthorized_signer_does_not_count():
    r = _record(threshold=2, signers="AD", authorized="ABC")
    out = am.verify_multisig(r)
    assert out["result"] == "FAIL"
    assert any(x.startswith("unauthorized_signer:") for x in out["reasons"])
    assert out["valid_signers"] == 1


def test_tampering_action_invalidates_signature():
    r = _record()
    r = copy.deepcopy(r)
    r["action"]["target"] = "attacker-controlled"
    out = am.verify_multisig(r)
    assert out["result"] == "FAIL"
    assert any(x.startswith("invalid_signature:") for x in out["reasons"])


def test_tampering_policy_threshold_invalidates_signature():
    r = _record(threshold=2, signers="AB", authorized="ABC")
    r = copy.deepcopy(r)
    r["policy"]["authorizedKeys"].append(KEYS["D"])
    out = am.verify_multisig(r)
    assert out["result"] == "FAIL"
    assert any(x.startswith("invalid_signature:") for x in out["reasons"])


def test_threshold_above_authorized_keys_is_invalid():
    out = am.verify_multisig(_record(threshold=4, signers="ABC", authorized="ABC"))
    assert out["result"] == "FAIL"
    assert "threshold_exceeds_authorized_keys" in out["reasons"]


def test_cli_pass_and_fail_exit_codes(tmp_path):
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps(_record()), encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-authority-multisig", str(ok)],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["result"] == "PASS"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(_record(signers="A")), encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-authority-multisig", str(bad)],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1
    assert json.loads(r.stdout)["result"] == "FAIL"
    r = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-authority-multisig", str(tmp_path / "missing.json")],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3
