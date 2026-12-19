"""G2: CAEP/SSF revocation signal folding."""

from uibc_core import revocation_signal as rs
from uibc_core.release_gate import UNKNOWN, FAIL

NOW = "2026-12-18T12:00:00Z"


def _signal(**over):
    sig = {
        "signal_type": "session_revoked",
        "subject": "did:example:agent",
        "issued_at": "2026-12-18T11:59:00Z",
        "source": "idp:01",
        "event_id": "evt-001",
    }
    sig.update(over)
    return sig


def test_fresh_signal_revokes_state():
    state = {"subject": "did:example:agent", "status": "active", "last_event_id": None}
    new_state, checks = rs.apply_signal(state, _signal(), set(), NOW, window_seconds=3600)
    assert new_state["status"] == "revoked"
    assert not any(c.verdict == FAIL for c in checks)


def test_account_disabled_maps_to_disabled():
    state = {"subject": "did:example:agent", "status": "active", "last_event_id": None}
    new_state, _ = rs.apply_signal(state, _signal(signal_type="account_disabled", event_id="evt-002"),
                                   set(), NOW, 3600)
    assert new_state["status"] == "disabled"


def test_replay_does_not_reapply():
    sig = _signal()
    known = {sig["event_id"]}
    state = {"subject": "did:example:agent", "status": "disabled", "last_event_id": "evt-001"}
    new_state, checks = rs.apply_signal(state, sig, known, NOW, 3600)
    assert any(c.verdict == FAIL and "replay" in c.name for c in checks)
    assert new_state["status"] == "disabled"


def test_stale_signal_is_fail():
    sig = _signal(issued_at="2026-12-18T09:00:00Z", event_id="evt-003")
    state = {"subject": "did:example:agent", "status": "active", "last_event_id": None}
    new_state, checks = rs.apply_signal(state, sig, set(), NOW, window_seconds=3600)
    assert any(c.verdict == FAIL and "freshness" in c.name for c in checks)
    assert new_state["status"] == "active"


def test_missing_subject_is_unknown():
    checks = rs.check_signal(_signal(subject=None), set(), NOW, 3600)
    assert any(c.verdict == UNKNOWN and "subject" in c.name for c in checks)


def test_unknown_signal_type_is_fail():
    checks = rs.check_signal(_signal(signal_type="telepathy"), set(), NOW, 3600)
    assert any(c.verdict == FAIL and "type" in c.name for c in checks)


def test_missing_context_or_fields_cannot_change_state_and_replay_ledger_is_updated():
    state = {"subject": "did:example:agent", "status": "active", "last_event_id": None}
    new_state, checks = rs.apply_signal(state, _signal(), set())
    assert new_state["status"] == "active"
    assert any(c.verdict == UNKNOWN for c in checks)

    incomplete = _signal(source="", event_id="evt-004")
    new_state, _ = rs.apply_signal(state, incomplete, set(), NOW, 3600)
    assert new_state["status"] == "active"

    known = set()
    new_state, _ = rs.apply_signal(state, _signal(event_id="evt-005"), known, NOW, 3600)
    assert new_state["status"] == "revoked"
    assert "evt-005" in known
    replay_state, replay_checks = rs.apply_signal(new_state, _signal(event_id="evt-005"), known, NOW, 3600)
    assert any(c.verdict == FAIL and "replay" in c.name for c in replay_checks)
    assert replay_state["status"] == new_state["status"]

    naive_state, checks = rs.apply_signal(state, _signal(issued_at="2026-12-18T11:59:00", event_id="evt-006"),
                                          set(), NOW, 3600)
    assert naive_state["status"] == "revoked"
    future_state, future_checks = rs.apply_signal(state, _signal(issued_at="2026-12-18T13:00:00Z", event_id="evt-007"),
                                                  set(), NOW, 3600)
    assert any(c.verdict == FAIL and "freshness" in c.name for c in future_checks)
    assert future_state["status"] == "active"
