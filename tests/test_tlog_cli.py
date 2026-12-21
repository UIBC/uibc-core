"""CLI exposure for RFC 6962 inclusion and consistency proofs."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from uibc_core import tlog

HERE = Path(__file__).resolve().parent.parent
LEAVES = tlog.build_log(["head-%02d" % i for i in range(7)])


def _inclusion(index=3, size=7):
    return {"kind": "inclusion", "index": index, "size": size,
            "leaf_hex": LEAVES[index].hex(),
            "root_hex": tlog.mth(LEAVES[:size]).hex(),
            "proof": [x.hex() for x in tlog.inclusion_proof(index, LEAVES[:size])]}


def _consistency(m=3, n=7):
    return {"kind": "consistency", "m": m, "n": n,
            "old_root_hex": tlog.mth(LEAVES[:m]).hex(),
            "new_root_hex": tlog.mth(LEAVES[:n]).hex(),
            "proof": [x.hex() for x in tlog.consistency_proof(m, LEAVES[:n])]}


def _run(tmp_path, doc):
    f = tmp_path / "proof.json"
    f.write_text(json.dumps(doc), encoding="utf-8")
    return subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-tlog", str(f)],
                          cwd=HERE, capture_output=True, text=True, encoding="utf-8")


def test_inclusion_proof_passes(tmp_path):
    r = _run(tmp_path, _inclusion())
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["result"] == "PASS"
    assert json.loads(r.stdout)["kind"] == "inclusion"


def test_tampered_inclusion_fails(tmp_path):
    doc = _inclusion()
    doc["root_hex"] = ("00" * 32)
    r = _run(tmp_path, doc)
    assert r.returncode == 1
    assert json.loads(r.stdout)["result"] == "FAIL"
    doc2 = _inclusion()
    doc2["proof"] = doc2["proof"][:-1]
    r = _run(tmp_path, doc2)
    assert r.returncode == 1


def test_consistency_proof_passes(tmp_path):
    r = _run(tmp_path, _consistency())
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["result"] == "PASS"
    assert json.loads(r.stdout)["kind"] == "consistency"


def test_tampered_consistency_fails(tmp_path):
    doc = _consistency()
    doc["old_root_hex"] = ("11" * 32)
    r = _run(tmp_path, doc)
    assert r.returncode == 1
    assert json.loads(r.stdout)["result"] == "FAIL"


def test_malformed_or_bad_kind_is_three(tmp_path):
    doc = _inclusion(); doc["kind"] = "other"
    r = _run(tmp_path, doc)
    assert r.returncode == 3 and "error:" in r.stderr
    doc = _inclusion(); doc["proof"] = ["zz"]
    r = _run(tmp_path, doc)
    assert r.returncode == 3
    r = _run(tmp_path, {"kind": "inclusion"})
    assert r.returncode == 3
