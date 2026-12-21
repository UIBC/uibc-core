"""Structural SD-JWT CLI: PASS 0 / FAIL 1 / UNKNOWN 3, explicit limitations."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def _record():
    return {"issuer": "did:example:iss", "holder": "did:example:holder",
            "issued_at": "2026-12-18T00:00:00Z",
            "disclosures": [{"digest": hashlib.sha256(b"role").hexdigest(),
                             "claim": "role", "value": "agent"}]}


def _run(tmp_path, record):
    f = tmp_path / "sdjwt.json"
    f.write_text(json.dumps(record), encoding="utf-8")
    return subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-sd-jwt", str(f)],
                          cwd=HERE, capture_output=True, text=True, encoding="utf-8")


def test_structural_presentation_passes_with_explicit_limits(tmp_path):
    r = _run(tmp_path, _record())
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["result"] == "PASS" and out["structural_only"] is True
    assert "does not verify issuer/holder signatures" in out["limitations"]


def test_missing_issuer_is_inconclusive_three(tmp_path):
    r = _run(tmp_path, _record())
    rec = _record(); rec["issuer"] = ""
    r = _run(tmp_path, rec)
    assert r.returncode == 3
    assert json.loads(r.stdout)["result"] == "INCONCLUSIVE"


def test_duplicate_claim_is_fail_one(tmp_path):
    rec = _record()
    rec["disclosures"].append({"digest": hashlib.sha256(b"x").hexdigest(),
                               "claim": "role", "value": "other"})
    r = _run(tmp_path, rec)
    assert r.returncode == 1
    assert json.loads(r.stdout)["result"] == "FAIL"
