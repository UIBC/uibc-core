"""Guards for the evidence-availability snapshot (never call it a ranking)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DOCS = HERE / "docs"


def _json():
    return json.loads((DOCS / "PASSPORT-MATRIX.json").read_text(encoding="utf-8"))


def test_curated_matrix_has_evidence_kind_and_consistent_totals():
    d = _json()
    allowed = set(d["evidence_kinds"])
    rows = d["results"]
    assert len(rows) == 30
    assert all(r.get("evidence_kind") in allowed for r in rows)
    assert len(set((r["system"], r["check"]) for r in rows)) == 30
    counted = {v: sum(r["verdict"] == v for r in rows) for v in ("PASS", "JUDGE", "UNKNOWN", "FAIL")}
    assert counted == d["totals"]
    assert d["as_of"] == "2026-12-20"
    # PASS may only come from an execution kind, never from spec text or a bare claim.
    for r in rows:
        if r["verdict"] == "PASS":
            assert r["evidence_kind"].startswith("executed_"), (r["system"], r["check"], r["evidence_kind"])


def test_no_independent_third_party_claim_in_matrix():
    d = _json()
    assert d["totals"]["PASS"] == 6
    assert all("independent" not in r["evidence_kind"] for r in d["results"])
    text = (DOCS / "PASSPORT-MATRIX.md").read_text(encoding="utf-8")
    assert "独立第三方实测 **0 格**" in text
    assert "实测通过" not in text


def test_curated_json_hash_is_recomputable():
    d = _json()
    stored = d.pop("json_sha256_16")
    want = hashlib.sha256(json.dumps(d, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    assert stored == want


def test_renderer_and_matrix_checks():
    r1 = subprocess.run([sys.executable, "tools/render_passport_matrix.py", "--check"],
                        cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r1.returncode == 0, r1.stdout + r1.stderr
    r2 = subprocess.run([sys.executable, "tools/passport_matrix.py", "--check", "--allow-partial"],
                        cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert "PARTIAL" in r2.stdout or "OK passport matrix" in r2.stdout


def test_html_is_escaped_and_does_not_swallow_placeholders():
    board = (DOCS / "PASSPORT-MATRIX-BOARD.html").read_text(encoding="utf-8")
    assert "&lt;domain&gt;" in board and "&lt;path&gt;" in board
    assert "<domain>" not in board and "<path>" not in board
