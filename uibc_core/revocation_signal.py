"""CAEP/SSF-style real-time revocation signal, folded into local state (G2 / U2, U3).

Why this exists
---------------
Authorization flows receive real-time signals such as CAEP `session-revoked`
or SSF/RISC `account-disabled`. The prior code records freshness and
revocation lists, but does not model an inbound signal and its fold into local
state. This module validates a signal and folds it conservatively:

  * a replay (event already seen) must not re-apply;
  * a stale signal outside the freshness window must not push a new state;
  * only a present, non-replay, fresh signal changes the local status.

Signal record:
  * `signal_type` - `session_revoked` / `account_disabled` / `token_revoked`;
  * `subject`     - the party the signal is about;
  * `issued_at`  - ISO-8601 UTC timestamp;
  * `source`     - signaling party/source;
  * `event_id`   - unique event identifier for replay detection;
  * `reason`     - optional human reason.

State: `{subject, status, last_event_id}` with status `active` / `revoked` /
`disabled`. Time parsing is local; this module does not contact a signal
endpoint or verify a signature.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = [
    "SIGNAL_TYPES",
    "STATUSES",
    "check_signal",
    "apply_signal",
]

SIGNAL_TYPES = ("session_revoked", "account_disabled", "token_revoked")
STATUSES = ("active", "revoked", "disabled")

_REVOKE = {"session_revoked", "token_revoked"}


def _parse(ts: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def check_signal(signal: dict, known_events: set[str] | None = None,
                 now: str | None = None, window_seconds: int | None = None) -> list[Check]:
    if known_events is None:
        known_events = set()
    checks: list[Check] = []

    stype = signal.get("signal_type")
    if stype not in SIGNAL_TYPES:
        checks.append(Check("signal:type", FAIL, "unknown signal type %r" % (stype,)))
    else:
        checks.append(Check("signal:type", PASS, ""))

    for field in ("subject", "source", "event_id"):
        value = signal.get(field)
        if not (isinstance(value, str) and value.strip()):
            checks.append(Check("signal:" + field, UNKNOWN, "absent"))
        else:
            checks.append(Check("signal:" + field, PASS, ""))

    issued = _parse(signal.get("issued_at", "")) if isinstance(signal.get("issued_at"), str) else None
    if issued is None:
        checks.append(Check("signal:issued_at", UNKNOWN, "issued_at absent or unparsable"))

    event_id = signal.get("event_id")
    if isinstance(event_id, str) and event_id and event_id in known_events:
        checks.append(Check("signal:replay", FAIL, "event already recorded: " + event_id))

    now_dt = _parse(now) if isinstance(now, str) else None
    window_ok = isinstance(window_seconds, int) and not isinstance(window_seconds, bool) and window_seconds >= 0
    if now_dt is None:
        checks.append(Check("signal:freshness", UNKNOWN, "evaluation time absent or unparsable"))
    if not window_ok:
        checks.append(Check("signal:freshness_window", UNKNOWN,
                            "freshness window must be a non-negative integer"))
    if issued is not None and now_dt is not None and window_ok:
        age = (now_dt - issued).total_seconds()
        if age < 0:
            checks.append(Check("signal:freshness", FAIL, "issued_at is later than evaluation time"))
        elif age > window_seconds:
            checks.append(Check("signal:freshness", FAIL,
                                "signal stale by %ds" % int(age - window_seconds)))
        else:
            checks.append(Check("signal:freshness", PASS, ""))
    return checks


def apply_signal(state: dict, signal: dict, known_events: set[str] | None = None,
                 now: str | None = None, window_seconds: int | None = None
                 ) -> tuple[dict, list[Check]]:
    """Fold a signal into state conservatively.

    Returns the (possibly unchanged) state and the checks. A replay or a stale
    signal leaves the previous state in place.
    """
    if known_events is None:
        known_events = set()
    checks = check_signal(signal, known_events, now, window_seconds)

    event_id = signal.get("event_id")
    subject = signal.get("subject")

    new_state = dict(state)
    fresh = bool(checks) and all(c.verdict == PASS for c in checks)
    if fresh and isinstance(subject, str) and subject.strip() and isinstance(event_id, str) and event_id:
        if signal.get("signal_type") in _REVOKE:
            new_state["status"] = "revoked"
        elif signal.get("signal_type") == "account_disabled":
            new_state["status"] = "disabled"
        new_state["subject"] = subject
        new_state["last_event_id"] = event_id
        known_events.add(event_id)
    return new_state, checks
