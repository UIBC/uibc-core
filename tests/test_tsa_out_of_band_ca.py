"""S16 trust root can be pinned outside the package under test.

Backward-compatible default: a package that carries its own CA is still judged
and the S16 detail now names that CA as package-carried, not out-of-band.  With
``--tsa-ca`` / ``verify(..., tsa_ca=...)`` only the caller bundle is used: a
self-signed package CA cannot satisfy it, while the real FreeTSA bundle can.
"""

from __future__ import annotations

import json
import shutil

import pytest

pytest.importorskip("asn1crypto")

from uibc_core.verify import verify

HERE = __import__("pathlib").Path(__file__).resolve().parent.parent
BASE = HERE / "fixtures" / "clean.uibc"
FIX = HERE / "tests" / "fixtures" / "anchor"
OTHER_CA = HERE / "tests" / "fixtures" / "neutral-anchor" / "timestamps" / "ca.pem"


def _package(tmp_path):
    pkg = tmp_path / "p.uibc"
    shutil.copytree(BASE, pkg)
    ev = pkg / "evidence"
    (ev / "tsa").mkdir()
    shutil.copy(FIX / "freetsa.tsr", ev / "tsa" / "t.tsr")
    shutil.copy(FIX / "freetsa_ca.pem", ev / "tsa" / "ca.pem")
    shutil.copy(FIX / "anchored_head.json", ev / "anchored_head.json")
    doc = {
        "scheme": "rfc3161", "tsa": "Free TSA",
        "tsr": "evidence/tsa/t.tsr", "cabundle": "evidence/tsa/ca.pem",
        "digest_of": "evidence/anchored_head.json",
    }
    (ev / "external_anchor.json").write_text(json.dumps(doc), encoding="utf-8")
    return pkg


def _s16(report):
    return next(c for c in report["checks"] if c["id"] == "S16")


def test_default_still_passes_but_names_package_ca(tmp_path):
    s16 = _s16(verify(str(_package(tmp_path))))
    assert s16["result"] == "PASS"
    assert "package-carried CA bundle (NOT out-of-band pinned)" in s16["detail"]


def test_caller_supplied_real_ca_passes_and_names_source(tmp_path):
    pkg = _package(tmp_path)
    ca = (FIX / "freetsa_ca.pem").read_bytes()
    s16 = _s16(verify(str(pkg), tsa_ca=ca))
    assert s16["result"] == "PASS"
    assert "caller-supplied out-of-band CA bundle" in s16["detail"]


def test_wrong_out_of_band_ca_cannot_ride_the_package_ca(tmp_path):
    pkg = _package(tmp_path)
    wrong = OTHER_CA.read_bytes()
    assert wrong != (FIX / "freetsa_ca.pem").read_bytes()
    s16 = _s16(verify(str(pkg), tsa_ca=wrong))
    assert s16["result"] == "FAIL", s16


def test_cli_tsa_ca_flag_reaches_verify(tmp_path):
    import subprocess, sys

    pkg = _package(tmp_path)
    ok = subprocess.run(
        [sys.executable, "-m", "uibc_core.cli", "verify", str(pkg), "--tsa-ca", str(FIX / "freetsa_ca.pem")],
        cwd=HERE, capture_output=True, text=True, encoding="utf-8",
    )
    # clean.uibc is unsigned, so overall is INCONCLUSIVE; S16 itself must PASS.
    assert ok.returncode == 3, ok.stderr
    report = json.loads(ok.stdout)
    assert _s16(report)["result"] == "PASS"
    assert "caller-supplied out-of-band CA bundle" in _s16(report)["detail"]
