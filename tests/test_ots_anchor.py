"""OpenTimestamps external anchor: pending vs block-header checked."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from uibc_core import ots_anchor

HERE = Path(__file__).resolve().parent.parent
pytest.importorskip("opentimestamps", reason="optional OpenTimestamps package not installed")


def _proof(data: bytes, blocks=()):
    from opentimestamps.core.op import OpSHA256
    from opentimestamps.core.serialize import BytesSerializationContext
    from opentimestamps.core.timestamp import (BitcoinBlockHeaderAttestation,
                                               DetachedTimestampFile, Timestamp)
    digest = hashlib.sha256(data).digest()
    ts = Timestamp(digest)
    for h in blocks:
        ts.attestations.add(BitcoinBlockHeaderAttestation(h))
    detached = DetachedTimestampFile(OpSHA256(), ts)
    ctx = BytesSerializationContext()
    detached.serialize(ctx)
    return ctx.getbytes()


def test_pending_calendar_is_inconclusive_not_pass():
    data = (HERE / "tests/fixtures/anchor/anchored_head.json").read_bytes()
    proof = (HERE / "tests/fixtures/anchor/anchored_head.json.ots").read_bytes()
    out = ots_anchor.verify_ots(data, proof)
    assert out["result"] == "INCONCLUSIVE"
    assert out["pending_attestations"] >= 1


def test_block_attestation_without_header_is_inconclusive():
    data = b"anchored bytes"
    out = ots_anchor.verify_ots(data, _proof(data, blocks=(123,)))
    assert out["result"] == "INCONCLUSIVE"
    assert out["block_attestations"][0]["height"] == 123
    assert any(r.startswith("block_header_unverified:") for r in out["reasons"])


def test_matching_supplied_block_json_passes():
    data = b"anchored bytes"
    proof = _proof(data, blocks=(123,))
    root = hashlib.sha256(data).digest()[::-1].hex()  # commitment is little-endian
    out = ots_anchor.verify_ots(data, proof, {"height": 123, "merkle_root": root})
    assert out["result"] == "PASS", out
    assert out["checked_blocks"] == 1


def test_mismatched_block_header_fails():
    data = b"anchored bytes"
    proof = _proof(data, blocks=(123,))
    out = ots_anchor.verify_ots(data, proof, {"height": 123, "merkle_root": "00" * 32})
    assert out["result"] == "FAIL"
    assert any(r.startswith("block_header_mismatch:") for r in out["reasons"])


def test_wrong_data_digest_fails():
    proof = (HERE / "tests/fixtures/anchor/anchored_head.json.ots").read_bytes()
    out = ots_anchor.verify_ots(b"other bytes", proof)
    assert out["result"] == "FAIL"
    assert "digest_mismatch" in out["reasons"]


def test_cli_exit_zero_three_one(tmp_path):
    data = b"anchored bytes"
    fdata = tmp_path / "data.bin"; fdata.write_bytes(data)
    fproof = tmp_path / "data.bin.ots"; fproof.write_bytes(_proof(data, blocks=(123,)))
    root = hashlib.sha256(data).digest()[::-1].hex()
    fblock = tmp_path / "block.json"; fblock.write_text(json.dumps({"height": 123, "merkle_root": root}), encoding="utf-8")
    base = [sys.executable, "-m", "uibc_core.cli", "verify-ots", "--data", str(fdata), "--proof", str(fproof)]
    r = subprocess.run(base + ["--block-json", str(fblock)], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["result"] == "PASS"
    r = subprocess.run(base, cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3
    fdata.write_bytes(b"tampered")
    r = subprocess.run(base, cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1
