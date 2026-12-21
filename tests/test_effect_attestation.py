"""Signed confirmed-effect attestation: trust root and tamper checks."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from uibc_core import canonical, ed25519, effect_attestation as ea

HERE = Path(__file__).resolve().parent.parent
SEED = hashlib.sha256(b"uibc-effect-observer").digest()
PUB = ed25519.publickey(SEED).hex()


def _record():
    r = {"schema": ea.SCHEMA,
         "observer": {"id": "observer-1", "publicKey": PUB},
         "effect": {"actionId": "A-1", "tool": "ticket.update", "target": "ticket/7",
                    "outcome": "confirmed", "observedAt": "2026-12-21T00:00:00Z",
                    "evidenceSha256": "ab" * 32}}
    sig = ed25519.sign(SEED, ea.DOMAIN + canonical.canonicalize(
        {k: r[k] for k in ("schema", "observer", "effect")}))
    r["signature"] = base64.b64encode(sig).decode("ascii")
    return r


def test_trusted_valid_attestation_passes():
    out = ea.verify_effect(_record(), trusted_keys=[PUB])
    assert out["result"] == "PASS", out


def test_without_trusted_root_is_inconclusive_not_pass():
    out = ea.verify_effect(_record())
    assert out["result"] == "INCONCLUSIVE"
    assert "trusted_keys_not_supplied" in out["reasons"]


def test_untrusted_observer_fails_even_with_valid_signature():
    other = ed25519.publickey(hashlib.sha256(b"other").digest()).hex()
    out = ea.verify_effect(_record(), trusted_keys=[other])
    assert out["result"] == "FAIL"
    assert "untrusted_observer" in out["reasons"]


def test_tampered_effect_fails_signature():
    r = copy.deepcopy(_record())
    r["effect"]["target"] = "ticket/8"
    out = ea.verify_effect(r, trusted_keys=[PUB])
    assert out["result"] == "FAIL"
    assert "signature_invalid" in out["reasons"]


def test_unconfirmed_outcome_fails_even_if_signed():
    r = copy.deepcopy(_record())
    r["effect"]["outcome"] = "attempted"
    sig = ed25519.sign(SEED, ea.DOMAIN + canonical.canonicalize(
        {k: r[k] for k in ("schema", "observer", "effect")}))
    r["signature"] = base64.b64encode(sig).decode("ascii")
    out = ea.verify_effect(r, trusted_keys=[PUB])
    assert out["result"] == "FAIL"
    assert "outcome_not_confirmed" in out["reasons"]


def test_cli_exit_zero_one_three(tmp_path):
    f = tmp_path / "att.json"
    f.write_text(json.dumps(_record()), encoding="utf-8")
    base = [sys.executable, "-m", "uibc_core.cli", "verify-effect-attestation", str(f)]
    r = subprocess.run(base + ["--trusted-key", PUB], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["result"] == "PASS"
    r = subprocess.run(base, cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3
    r = subprocess.run(base + ["--trusted-key", "00" * 32], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1
