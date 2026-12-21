"""S16 accepts an OpenTimestamps anchor in verify when block headers are supplied."""

from __future__ import annotations

import hashlib
import json
import shutil

import pytest

pytest.importorskip("opentimestamps")

from uibc_core.verify import verify

HERE = __import__("pathlib").Path(__file__).resolve().parent.parent
BASE = HERE / "fixtures" / "clean.uibc"


def _proof(data: bytes, height: int = 123):
    from opentimestamps.core.op import OpSHA256
    from opentimestamps.core.serialize import BytesSerializationContext
    from opentimestamps.core.timestamp import (BitcoinBlockHeaderAttestation,
                                               DetachedTimestampFile, Timestamp)
    digest = hashlib.sha256(data).digest()
    ts = Timestamp(digest)
    ts.attestations.add(BitcoinBlockHeaderAttestation(height))
    detached = DetachedTimestampFile(OpSHA256(), ts)
    ctx = BytesSerializationContext()
    detached.serialize(ctx)
    return ctx.getbytes()


def _package(tmp_path):
    pkg = tmp_path / "p.uibc"
    shutil.copytree(BASE, pkg)
    ev = pkg / "evidence"
    manifest = (pkg / "manifest.json").read_bytes()
    (ev / "manifest.ots").write_bytes(_proof(manifest))
    (ev / "external_anchor.json").write_text(json.dumps({
        "scheme": "opentimestamps", "digest_of": "manifest.json",
        "ots": "evidence/manifest.ots",
    }), encoding="utf-8")
    return pkg


def _s16(report):
    return next(c for c in report["checks"] if c["id"] == "S16")


def _matching_block(pkg):
    root = hashlib.sha256((pkg / "manifest.json").read_bytes()).digest()[::-1].hex()
    return {"height": 123, "merkle_root": root}


def test_ots_block_header_supplied_makes_s16_pass(tmp_path):
    pkg = _package(tmp_path)
    s16 = _s16(verify(str(pkg), ots_block_headers=_matching_block(pkg)))
    assert s16["result"] == "PASS", s16
    assert "OpenTimestamps proof dates" in s16["detail"]
    assert "caller-supplied block JSON" in s16["detail"]


def test_ots_without_block_header_is_inconclusive(tmp_path):
    pkg = _package(tmp_path)
    s16 = _s16(verify(str(pkg)))
    assert s16["result"] == "INCONCLUSIVE", s16
    assert "not yet enough for PASS" in s16["detail"]


def test_ots_wrong_header_fails_s16(tmp_path):
    pkg = _package(tmp_path)
    s16 = _s16(verify(str(pkg), ots_block_headers=[{"height": 123, "merkle_root": "00" * 32}]))
    assert s16["result"] == "FAIL", s16
    assert "block_header_mismatch" in s16["detail"]
