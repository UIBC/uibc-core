"""Authority lifecycle state machine (C10 / 权限生命周期状态机).

Why this exists
---------------
Authority is not a single verdict: it passes through activation, delegation,
suspension, restriction, and revocation, and a verifier can establish only what
the current state and transition support. The seven-state verdict vocabulary
(G-result states) reports a check outcome; this module models the delegated
authority's own lifecycle and whether a recorded transition is legal.

States:
  * `activation`  - established, not yet effective;
  * `delegation`  - authority in use, may be re-delegated;
  * `suspension`  - temporarily restricted, causes still recorded;
  * `restriction` - scope imposed or released;
  * `revocation`  - terminal, irreversible.

Allowed transitions:
  * activation      -> delegation;
  * delegation      -> delegation | suspension | restriction | revocation;
  * suspension      -> delegation | revocation;
  * restriction     -> delegation | revocation;
  * revocation      -> (terminal, no outgoing).

Rules: unknown state -> FAIL; missing state/prior -> UNKNOWN; an illegal
transition -> FAIL. This module checks the recorded transition only; it does
not verify a signature or read a status server.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = ["LIFECYCLE_STATES", "lifecycle_report", "audit_transition"]

LIFECYCLE_STATES = ("activation", "delegation", "suspension", "restriction", "revocation")

_ALLOWED = {
    "activation": {"delegation"},
    "delegation": {"delegation", "suspension", "restriction", "revocation"},
    "suspension": {"delegation", "revocation"},
    "restriction": {"delegation", "revocation"},
    "revocation": set(),
}


def audit_transition(record: dict) -> list[Check]:
    checks: list[Check] = []

    if not isinstance(record, dict):
        return [Check("lifecycle:shape", UNKNOWN, "lifecycle record is not a record")]

    authority_id = record.get("authority_id")
    if not isinstance(authority_id, str) or not authority_id.strip():
        checks.append(Check("lifecycle:authority", UNKNOWN, "authority id absent"))

    state = record.get("state")
    prior = record.get("prior_state")

    if state is None:
        checks.append(Check("lifecycle:state", UNKNOWN, "current state absent"))
    elif state not in LIFECYCLE_STATES:
        checks.append(Check("lifecycle:state", FAIL, "unknown state %r" % (state,)))

    if prior is None:
        checks.append(Check("lifecycle:prior", UNKNOWN, "prior state absent"))
    elif prior not in LIFECYCLE_STATES:
        checks.append(Check("lifecycle:prior", FAIL, "unknown prior state %r" % (prior,)))

    if (state in LIFECYCLE_STATES and prior in LIFECYCLE_STATES
            and state not in _ALLOWED[prior]):
        checks.append(Check("lifecycle:transition", FAIL,
                            "illegal transition %s -> %s" % (prior, state)))
    elif state in LIFECYCLE_STATES and prior in LIFECYCLE_STATES:
        checks.append(Check("lifecycle:transition", PASS, ""))

    return checks


def lifecycle_report(record: dict) -> dict:
    """Plain-data report: current state and whether the recorded transition is legal."""
    if not isinstance(record, dict):
        return {"state": None, "transition_valid": False}

    checks = audit_transition(record)
    valid = bool(checks) and all(c.verdict == PASS for c in checks)
    return {"state": record.get("state"), "transition_valid": valid}
