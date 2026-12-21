"""S16 accepts a Rekor entry when checkpoint and entry-body digest bind the data."""

from __future__ import annotations

import json
import shutil

import pytest

pytest.importorskip("cryptography")

from uibc_core.verify import verify

HERE = __import__("pathlib").Path(__file__).resolve().parent.parent
BASE = HERE / "fixtures" / "clean.uibc"
FIX = HERE / "tests" / "fixtures" / "anchor"


def _package(tmp_path):
    pkg = tmp_path / "p.uibc"
    shutil.copytree(BASE, pkg)
    ev = pkg / "evidence"
    shutil.copy(FIX / "anchored_head.json", ev / "anchored_head.json")
    shutil.copy(FIX / "rekor_entry.json", ev / "rekor_entry.json")
    (ev / "external_anchor.json").write_text(json.dumps({
        "scheme": "rekor", "digest_of": "evidence/anchored_head.json",
        "entry": "evidence/rekor_entry.json",
    }), encoding="utf-8")
    return pkg


def _s16(report):
    return next(c for c in report["checks"] if c["id"] == "S16")


def test_rekor_entry_with_log_key_passes_s16(tmp_path):
    pkg = _package(tmp_path)
    key = (FIX / "rekor_log_pub.pem").read_bytes()
    s16 = _s16(verify(str(pkg), rekor_log_key=key))
    assert s16["result"] == "PASS", s16
    assert "Rekor inclusion path folds" in s16["detail"]
    assert "caller-supplied Rekor log key" in s16["detail"]


def test_rekor_without_log_key_is_inconclusive(tmp_path):
    s16 = _s16(verify(str(_package(tmp_path))))
    assert s16["result"] == "INCONCLUSIVE", s16
    assert "rekor_log_key_not_supplied" in s16["detail"]


def test_rekor_wrong_log_key_fails_s16(tmp_path):
    pkg = _package(tmp_path)
    wrong = (FIX / "freetsa_ca.pem").read_bytes()
    s16 = _s16(verify(str(pkg), rekor_log_key=wrong))
    assert s16["result"] == "FAIL", s16
    assert "Rekor:" in s16["detail"]
