"""Offline k-of-n witness quorum over a checkpoint head."""

from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from uibc_core import signing, witness, witness_registry as wr

HERE = Path(__file__).resolve().parent.parent
SEEDS = {n: hashlib.sha256(("uibc-witness-" + n).encode()).digest()
         for n in ("W1", "W2", "W3", "SEAL")}


def _pub(seed):
    return base64.b64encode(signing.ed_public_key(seed)).decode("ascii")


def _policy(names=("W1", "W2", "W3"), quorum=2):
    return {"schema": "uibc-witness-policy/0.1", "quorum": quorum,
            "witnesses": [{"id": n, "public_key": _pub(SEEDS[n])} for n in names]}


def _quorum_doc(names=("W1", "W2"), checkpoint="head-abc", policy_names=("W1", "W2", "W3")):
    return {
        "policy": _policy(policy_names, 2),
        "cosignatures": [witness.cosign(checkpoint, SEEDS[n], n) for n in names],
        "checkpoint_head": checkpoint,
        "seal_public_key": _pub(SEEDS["SEAL"]),
    }


def test_two_distinct_witnesses_meet_two_of_three():
    doc = _quorum_doc()
    ok, report = wr.verify_quorum(doc["policy"], doc["cosignatures"],
                                  doc["checkpoint_head"], doc["seal_public_key"])
    assert ok is True
    assert report["valid"] == ["W1", "W2"]
    assert report["rejected"] == []


def test_one_witness_does_not_meet_quorum():
    doc = _quorum_doc(names=("W1",))
    ok, report = wr.verify_quorum(doc["policy"], doc["cosignatures"],
                                  doc["checkpoint_head"], doc["seal_public_key"])
    assert ok is False
    assert report["satisfied"] is False


def test_duplicate_witness_cannot_count_twice():
    doc = _quorum_doc(names=("W1",))
    doc["cosignatures"].append(doc["cosignatures"][0])
    ok, report = wr.verify_quorum(doc["policy"], doc["cosignatures"],
                                  doc["checkpoint_head"], doc["seal_public_key"])
    assert ok is False
    assert any(r["reason"] == "duplicate witness" for r in report["rejected"])


def test_seal_key_cannot_be_a_witness():
    doc = _quorum_doc(names=(), policy_names=("W1", "SEAL"))
    doc["cosignatures"] = [witness.cosign(doc["checkpoint_head"], SEEDS["SEAL"], "SEAL"),
                           witness.cosign(doc["checkpoint_head"], SEEDS["W1"], "W1")]
    ok, report = wr.verify_quorum(doc["policy"], doc["cosignatures"],
                                  doc["checkpoint_head"], doc["seal_public_key"])
    assert ok is False
    assert any(r["reason"] == "witness is the seal key" for r in report["rejected"])


def test_wrong_checkpoint_or_tampered_signature_is_rejected():
    doc = _quorum_doc()
    bad = doc["cosignatures"][0]["signature"]
    doc["cosignatures"][0]["signature"] = "A" * len(bad)
    ok, report = wr.verify_quorum(doc["policy"], doc["cosignatures"],
                                  doc["checkpoint_head"], doc["seal_public_key"])
    assert ok is False and any(r["reason"] == "cosignature invalid" for r in report["rejected"])
    # signature over another checkpoint does not transfer
    other = witness.cosign("another-head", SEEDS["W1"], "W1")
    ok2, _ = wr.verify_quorum(doc["policy"], [other], doc["checkpoint_head"], doc["seal_public_key"])
    assert ok2 is False


def test_policy_rejects_duplicate_key_or_id():
    p = _policy()
    p["witnesses"][1]["public_key"] = p["witnesses"][0]["public_key"]
    with pytest.raises(ValueError, match="public_key"):
        wr.load_policy(p)
    p2 = _policy()
    p2["witnesses"][1]["id"] = p2["witnesses"][0]["id"]
    with pytest.raises(ValueError, match="id"):
        wr.load_policy(p2)
    p3 = _policy()
    p3["witnesses"][0]["public_key"] = "not-base64!!"
    with pytest.raises(ValueError, match="public_key"):
        wr.load_policy(p3)


def test_cli_exit_zero_one_three(tmp_path):
    doc = _quorum_doc()
    f = tmp_path / "quorum.json"; f.write_text(json.dumps(doc), encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-witness-quorum", str(f)],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["result"] == "PASS"
    doc["cosignatures"] = doc["cosignatures"][:1]
    f.write_text(json.dumps(doc), encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-witness-quorum", str(f)],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1
    assert json.loads(r.stdout)["result"] == "FAIL"
    f.write_text("{not json", encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-witness-quorum", str(f)],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3
