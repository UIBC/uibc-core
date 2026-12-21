"""CLI exposure for authority_at_dispatch: 0 allow / 1 refuse / 3 error."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PAYLOAD = b"body: one support ticket\n"


def _record():
    return {
        "contractId": "https://probityai.github.io/agent-evidence-observer/contract/authority-at-dispatch/v1",
        "decisionTime": "2026-10-03T12:00:00Z",
        "attempt": {"attemptId": "cli", "runId": "cli"},
        "authorityEvidence": {
            "evidenceAgeSeconds": 30, "maxAgeSeconds": 180,
            "observedAt": "2026-10-03T11:59:30Z", "revision": "status-cli",
            "revokedGrants": [], "source": "signed-status-snapshot",
        },
        "approvedAction": {
            "approvedAt": "2026-10-03T11:55:00Z",
            "payloadSha256": hashlib.sha256(PAYLOAD).hexdigest(),
            "target": "queue/support", "tool": "ticket.create",
        },
        "delegation": [
            {"grantId": "g1", "grantor": "human:approver", "grantee": "agent:dispatcher",
             "notBefore": "2026-10-03T11:50:00Z", "expiresAt": "2026-10-03T13:00:00Z",
             "scope": ["ticket.create"]},
        ],
        "dispatch": {"payloadFile": "dispatched.bin", "target": "queue/support",
                     "tool": "ticket.create"},
    }


def _case(tmp_path, record=None):
    d = tmp_path / "case"
    d.mkdir()
    (d / "dispatched.bin").write_bytes(PAYLOAD)
    (d / "record.json").write_text(json.dumps(record or _record()), encoding="utf-8")
    return d


def _run(path):
    return subprocess.run(
        [sys.executable, "-m", "uibc_core.cli", "verify-authority-at-dispatch", str(path)],
        cwd=HERE, capture_output=True, text=True, encoding="utf-8",
    )


def test_cli_allow_exit_zero(tmp_path):
    r = _run(_case(tmp_path))
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["decision"] == "allow"
    assert json.loads(r.stdout)["reason"] == "authorized"


def test_cli_refuse_payload_mismatch_exit_one(tmp_path):
    case = _case(tmp_path)
    (case / "dispatched.bin").write_bytes(b"different body\n")
    r = _run(case)
    assert r.returncode == 1, r.stderr
    out = json.loads(r.stdout)
    assert out["decision"] == "deny"
    assert out["reason"] == "dispatch_not_approved"


def test_cli_missing_or_unreadable_is_three(tmp_path):
    r = _run(tmp_path / "does-not-exist")
    assert r.returncode == 3
    # A record with a missing dispatch payloadFile is reported as error, not allow/deny.
    case = _case(tmp_path)
    (case / "dispatched.bin").unlink()
    r = _run(case / "record.json")
    assert r.returncode == 3
    assert "error" in json.loads(r.stdout)
