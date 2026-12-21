"""Runtime guard helper: allow only on judge allow; denied attempts leave evidence."""

from __future__ import annotations

import hashlib
import json

from uibc_core import runtime

PAYLOAD = b"body: one support ticket\n"


def _record():
    return {
        "contractId": "https://probityai.github.io/agent-evidence-observer/contract/authority-at-dispatch/v1",
        "decisionTime": "2026-10-03T12:00:00Z", "attempt": {"attemptId": "g", "runId": "g"},
        "authorityEvidence": {"evidenceAgeSeconds": 30, "maxAgeSeconds": 180,
                              "observedAt": "2026-10-03T11:59:30Z", "revision": "g",
                              "revokedGrants": [], "source": "signed-status-snapshot"},
        "approvedAction": {"approvedAt": "2026-10-03T11:55:00Z",
                           "payloadSha256": hashlib.sha256(PAYLOAD).hexdigest(),
                           "target": "queue/support", "tool": "ticket.create"},
        "delegation": [{"grantId": "g1", "grantor": "human:approver",
                        "grantee": "agent:dispatcher", "notBefore": "2026-10-03T11:50:00Z",
                        "expiresAt": "2026-10-03T13:00:00Z", "scope": ["ticket.create"]}],
        "dispatch": {"payloadFile": "dispatched.bin", "target": "queue/support",
                     "tool": "ticket.create"},
    }


def _case(tmp_path, payload=PAYLOAD):
    d = tmp_path / "case"; d.mkdir()
    (d / "dispatched.bin").write_bytes(payload)
    (d / "record.json").write_text(json.dumps(_record()), encoding="utf-8")
    return d


def test_allowed_record_executes_callable(tmp_path):
    calls = []
    out = runtime.guard_dispatch(_case(tmp_path), lambda: calls.append("ran") or "done")
    assert out["decision"] == "allow" and out["executed"] is True
    assert out["result"] == "done" and calls == ["ran"]


def test_denied_dispatch_never_calls_callable_and_writes_refusal(tmp_path):
    case = _case(tmp_path, b"different body\n")
    log = tmp_path / "refusal.json"
    calls = []
    out = runtime.guard_dispatch(case, lambda: calls.append("ran"), refuse_log=str(log))
    assert out["decision"] == "deny" and out["executed"] is False and calls == []
    saved = json.loads(log.read_text(encoding="utf-8"))
    assert saved["schema"] == "uibc-runtime-refusal/1"
    assert saved["blocked"] is True and saved["report"]["decision"] == "deny"
    assert "callable was not invoked" in saved["note"]


def test_unreadable_case_fails_closed(tmp_path):
    calls = []
    out = runtime.guard_dispatch(tmp_path / "missing", lambda: calls.append("ran"))
    assert out["decision"] == "deny" and out["executed"] is False and calls == []


def test_timeout_after_dispatch_writes_refusal_receipt_with_unknown_outcome(tmp_path):
    case = _case(tmp_path)
    log = tmp_path / "timeout.json"
    def slow():
        raise TimeoutError("exceeded 5s")
    out = runtime.guard_dispatch(case, slow, refuse_log=str(log))
    assert out["decision"] == "timeout" and out["executed"] is True
    assert out["outcome"] == "unknown"
    saved = json.loads(log.read_text(encoding="utf-8"))
    assert saved["reason"] == "timeout" and saved["blocked"] is False
    assert saved["outcome"] == "unknown"
    assert "action may have partially executed, effect unknown" in saved["note"]
