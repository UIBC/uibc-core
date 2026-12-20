"""Guards for the testcase-registry snapshot that came in on the batch1 branch."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REG = ROOT / "testcase-registry"

# testcase-registry/ ships with the repository, not with the sdist (same
# contract as .githooks in test_pre_push_hook.py).
pytestmark = pytest.mark.skipif(
    not REG.exists(),
    reason="testcase-registry ships with the repository, not with the sdist")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cases():
    path = REG / "cases" / "local-core.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def test_export_manifest_hashes_every_export():
    manifest = REG / "MANIFEST.sha256"
    rows = [line for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 21
    entries = {}
    for row in rows:
        digest, rel = row.split("  ", 1)
        assert rel.startswith("exports/") and rel not in entries
        entries[rel] = digest
    actual = {"exports/" + p.name for p in (REG / "exports").iterdir() if p.is_file()}
    assert set(entries) == actual, "manifest and exports/ disagree"
    assert all(_sha(REG / rel) == digest for rel, digest in entries.items())


def test_case_ids_are_unique_and_the_headline_counts_are_current():
    cases = _cases()
    assert len(cases) == 394
    assert len({c["case_id"] for c in cases}) == 394
    # These are the numbers the README says out loud; keep them honest.
    assert sum(1 for c in cases if c.get("probe")) == 378
    assert sum(1 for c in cases if (c.get("evidence") or {}).get("receipt_ref")) == 21
    assert sum(1 for c in cases if c.get("verdict_expect") is None) == 31
    assert sum(1 for c in cases if c.get("strength") == "gap") == 0
    assert sum(1 for c in cases if c.get("strength") == "not-applicable") == 16
    assert sum(1 for c in cases if c.get("status") == "deprecated") == 8


def test_standards_and_candidate_inbox_are_present_but_not_claimed_verified():
    standards = [json.loads(line) for line in
                 (REG / "standards" / "standards.jsonl").read_text(encoding="utf-8").splitlines()
                 if line.strip()]
    assert len(standards) == 44
    assert all(s.get("reachability") in ("unverified", "reachable") for s in standards)
    assert sum(1 for s in standards if s.get("reachability") == "reachable") == 44
    assert all(s.get("url") and s.get("version") and s.get("source_date")
               and s.get("source_sha256") for s in standards)
    assert all(s.get("source_date_basis") for s in standards)
    assert all(s.get("status") == "gap" for s in standards)
    neighbors = [json.loads(line) for line in
                 (REG / "inbox" / "neighbors.jsonl").read_text(encoding="utf-8").splitlines()
                 if line.strip()]
    competitors = [json.loads(line) for line in
                   (REG / "inbox" / "competitors.jsonl").read_text(encoding="utf-8").splitlines()
                   if line.strip()]
    assert (len(neighbors), len(competitors)) == (38, 16)
    assert all(c.get("candidate_state") == "rejected"
               for c in neighbors + competitors)


def test_every_vector_case_has_one_scoped_probe():
    cases = _cases()
    vectors = [c for c in cases if (c.get("fixture_ref") or "").startswith("vectors/")]
    assert len(vectors) == 343
    for c in vectors:
        probe = c.get("probe") or {}
        cmd = probe.get("cmd", "")
        assert "--case" in cmd, (c["case_id"], cmd)
        assert c["fixture_ref"].split("/")[-1] in cmd, (c["case_id"], cmd)
        assert (probe.get("expect") or {}).get("exit") == 0


def test_rebuilding_an_unchanged_registry_is_an_identity(tmp_path):
    copy = tmp_path / "testcase-registry"
    shutil.copytree(REG, copy)
    before = {p.relative_to(copy).as_posix(): _sha(p)
              for p in copy.rglob("*") if p.is_file()}
    run = subprocess.run([sys.executable, str(copy / "tools" / "build_registry.py")],
                         cwd=str(copy), capture_output=True, text=True,
                         encoding="utf-8", timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    after = {p.relative_to(copy).as_posix(): _sha(p)
             for p in copy.rglob("*") if p.is_file()}
    assert after == before, (
        "build_registry.py changed the snapshot: "
        + ", ".join(sorted(set(after) ^ set(before))
                    or [k for k in before if after.get(k) != before[k]]))

    audit = subprocess.run([sys.executable, str(copy / "tools" / "audit_consistency.py")],
                           cwd=str(copy), capture_output=True, text=True,
                           encoding="utf-8", timeout=120)
    assert audit.returncode == 0, audit.stdout + audit.stderr
    data = json.loads((copy / "exports" / "consistency-audit.json").read_text(encoding="utf-8"))
    assert data["meta"]["error_count"] == 0
    assert data["meta"]["warning_count"] == 1

    seal = subprocess.run([sys.executable, str(copy / "tools" / "seal_check.py")],
                          cwd=str(copy), capture_output=True, text=True,
                          encoding="utf-8", timeout=120)
    assert seal.returncode == 0, seal.stdout + seal.stderr
