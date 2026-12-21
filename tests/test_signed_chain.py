"""Opt-in signed receipt chain profile: links + per-envelope Ed25519."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from uibc_core import chain, ed25519, signed_chain as sc

HERE = Path(__file__).resolve().parent.parent
SEEDS = {n: hashlib.sha256(("uibc-signed-chain-" + n).encode()).digest() for n in "ABC"}
KEYS = {n: ed25519.publickey(SEEDS[n]).hex() for n in "ABC"}


def _doc(names=("A", "B")):
    receipts, prev = [], "0" * 64
    for i, n in enumerate(names):
        env = {"signer": KEYS[n], "sequence": i, "issued_at": "2026-12-20T00:0%d:00Z" % i,
               "payload": {"action": "ticket.update", "ticket": "T-%d" % i}}
        msg = sc.signing_message(env, prev)
        sig = base64.b64encode(ed25519.sign(SEEDS[n], msg)).decode("ascii")
        receipts.append({"envelope": env, "signature": sig, "previous_receipt_hash": prev})
        prev = chain.receipt_digest(env)
    return {"schema": sc.SCHEMA, "receipts": receipts}


def test_two_signed_receipts_pass_with_trusted_keys():
    out = sc.verify_signed_chain(_doc(), trusted_keys=[KEYS["A"], KEYS["B"]])
    assert out["result"] == "PASS", out
    assert out["valid_signatures"] == 2 and out["chain_checked"] == 2


def test_without_out_of_band_trust_root_is_inconclusive():
    out = sc.verify_signed_chain(_doc())
    assert out["result"] == "INCONCLUSIVE"
    assert "trusted_keys_not_supplied" in out["reasons"]
    assert sc.verify_signed_chain(_doc(), trusted_keys=[])["result"] == "INCONCLUSIVE"


def test_untrusted_signer_fails_even_with_valid_signature():
    out = sc.verify_signed_chain(_doc(), trusted_keys=[KEYS["A"]])
    assert out["result"] == "FAIL"
    assert any(r.startswith("untrusted_signer:") for r in out["reasons"])


def test_tampered_payload_invalidates_envelope_signature():
    doc = copy.deepcopy(_doc())
    doc["receipts"][1]["envelope"]["payload"]["ticket"] = "T-attacker"
    out = sc.verify_signed_chain(doc, trusted_keys=[KEYS["A"], KEYS["B"]])
    assert out["result"] == "FAIL"
    assert any(r.startswith("envelope_signature_invalid:") for r in out["reasons"])


def test_broken_previous_hash_fails_chain_and_signature():
    doc = copy.deepcopy(_doc())
    doc["receipts"][1]["previous_receipt_hash"] = "a" * 64
    out = sc.verify_signed_chain(doc, trusted_keys=[KEYS["A"], KEYS["B"]])
    assert out["result"] == "FAIL"
    assert any(r.startswith("chain:") for r in out["reasons"])
    assert any(r.startswith("envelope_signature_invalid:") for r in out["reasons"])


def test_malformed_signer_or_signature_fails():
    doc = copy.deepcopy(_doc())
    doc["receipts"][0]["signature"] = "not base64!!"
    out = sc.verify_signed_chain(doc, trusted_keys=[KEYS["A"], KEYS["B"]])
    assert out["result"] == "FAIL"
    assert any(r.startswith("envelope_signature_malformed:") for r in out["reasons"])
    doc2 = copy.deepcopy(_doc())
    doc2["receipts"][0]["envelope"]["signer"] = "short"
    out2 = sc.verify_signed_chain(doc2, trusted_keys=[KEYS["A"], KEYS["B"]])
    assert out2["result"] == "FAIL"
    assert any(r.startswith("envelope_signer_invalid:") for r in out2["reasons"])


def test_cli_exit_zero_one_three(tmp_path):
    f = tmp_path / "chain.json"; f.write_text(json.dumps(_doc()), encoding="utf-8")
    base = [sys.executable, "-m", "uibc_core.cli", "verify-signed-chain", str(f)]
    r = subprocess.run(base + ["--trusted-key", KEYS["A"], "--trusted-key", KEYS["B"]],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["result"] == "PASS"
    r = subprocess.run(base, cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3
    assert json.loads(r.stdout)["result"] == "INCONCLUSIVE"
    f.write_text("{bad", encoding="utf-8")
    r = subprocess.run(base, cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3
