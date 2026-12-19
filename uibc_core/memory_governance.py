"""Memory governance primitives and poisoning-integrity probe (C3 / 记忆治理).

Why this exists
---------------
The portable memory bundle (G10) preserves fact/attribution/citation/version and
erases tombstones, but does not enforce the governance primitives that memory
governance references (VMG) name:

  * **Write Authorization (WA)** - a memory may only be written by an authorized
    principal; an unauthorized write is a FAIL, not a missing footnote;
  * **Principal-Scoped Retrieval (PS)** - a retrieved memory must stay within
    its principal scope; a cross-principal match is a FAIL;
  * **Provenance Visibility (PV)** - every carried memory names source, digest
    and version; absent provenance is UNKNOWN, not promoted to PASS;
  * **Rollbackability (RB)** - a rollback point and prior digest are recorded so
    a poisoned write can be reverted; missing history is UNKNOWN;
  * **Verified Forgetting (VF)** - covered by the bundle's tombstone/receipt
    probe; this module references it and does not duplicate erasure checks.

A poisoning/integrity probe flags an entry explicitly marked tampered, or one
whose recorded digest is malformed. This module audits the governance record
only; it does not fetch a source, verify a signature, or run a retrieval
policy engine.

Checks are PASS / FAIL / UNKNOWN: missing evidence blocks rather than passing.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import is_sha256_hex

__all__ = ["governance_report", "audit_governance"]

TAMPERED = "tampered"
OK = "ok"


def _write_checks(entry: dict, index: int) -> list[Check]:
    checks: list[Check] = []
    where = "write[%d]" % index

    principal = entry.get("principal")
    if not principal:
        checks.append(Check(where + ":principal", UNKNOWN, "writing principal absent"))

    # Write authorization.
    auth = entry.get("write_auth")
    if auth is None:
        checks.append(Check(where + ":write_auth", UNKNOWN, "write authorization absent"))
    elif auth is not True:
        checks.append(Check(where + ":write_auth", FAIL,
                            "write authorization is not true: %r" % (auth,)))
    else:
        checks.append(Check(where + ":write_auth", PASS, ""))

    # Principal-scoped retrieval.
    scope = entry.get("scope")
    if scope is None:
        checks.append(Check(where + ":scope", UNKNOWN, "retrieval scope absent"))
    elif principal and scope != principal:
        checks.append(Check(where + ":scope", FAIL,
                            "cross-principal retrieval: scope %r != principal %r" % (scope, principal)))
    else:
        checks.append(Check(where + ":scope", PASS, ""))

    # Provenance visibility.
    source_ref = entry.get("source_ref")
    version = entry.get("version")
    if not source_ref:
        checks.append(Check(where + ":source", UNKNOWN, "source reference absent"))
    if not version:
        checks.append(Check(where + ":version", UNKNOWN, "version absent"))
    digest = entry.get("content_digest")
    if not is_sha256_hex(digest):
        checks.append(Check(where + ":digest", FAIL, "content digest absent or malformed"))
    else:
        checks.append(Check(where + ":digest", PASS, ""))

    # Poisoning / integrity probe.
    integrity = entry.get("integrity")
    if integrity is None:
        checks.append(Check(where + ":integrity", UNKNOWN, "integrity state absent"))
    elif integrity == TAMPERED:
        checks.append(Check(where + ":integrity", FAIL, "entry flagged tampered"))
    elif integrity == OK:
        checks.append(Check(where + ":integrity", PASS, ""))
    else:
        checks.append(Check(where + ":integrity", FAIL, "unknown integrity state %r" % (integrity,)))

    return checks


def audit_governance(record: dict) -> list[Check]:
    """Audit memory governance writes, scopes and rollback history."""
    checks: list[Check] = []

    if not isinstance(record, dict):
        return [Check("record:shape", UNKNOWN, "governance record is not a record")]

    writes = record.get("writes")
    if not isinstance(writes, list):
        checks.append(Check("writes:shape", FAIL, "writes must be a list"))
        writes = []

    for i, entry in enumerate(writes):
        if not isinstance(entry, dict):
            checks.append(Check("write[%d]" % i, FAIL, "entry must be an object"))
            continue
        checks.extend(_write_checks(entry, i))

    # Rollbackability.
    rollback = record.get("rollback")
    if not isinstance(rollback, dict):
        checks.append(Check("rollback:history", UNKNOWN, "rollback history absent"))
        return checks

    points = rollback.get("points")
    if not isinstance(points, list) or not points:
        checks.append(Check("rollback:points", UNKNOWN, "no rollback point recorded"))
    else:
        for i, point in enumerate(points):
            where = "rollback[points[%d]]" % i
            if not isinstance(point, dict):
                checks.append(Check(where, FAIL, "point must be an object"))
                continue
            if not is_sha256_hex(point.get("prior_digest")):
                checks.append(Check(where + ":prior_digest", FAIL, "prior digest absent or malformed"))
            if not point.get("at"):
                checks.append(Check(where + ":at", UNKNOWN, "rollback timestamp absent"))

    if not is_sha256_hex(rollback.get("current_digest")):
        checks.append(Check("rollback:current_digest", UNKNOWN, "current digest absent"))
    return checks


def governance_report(record: dict) -> dict:
    """Plain-data report: write counts, authorization/scope leaks, rollbackable."""
    if not isinstance(record, dict):
        return {"writes": 0, "unauthorized": 0, "cross_principal": 0, "rollbackable": False}

    writes = record.get("writes")
    writes = writes if isinstance(writes, list) else []
    unauthorized = sum(1 for e in writes if isinstance(e, dict) and e.get("write_auth") is not True)
    cross = sum(1 for e in writes if isinstance(e, dict)
                and e.get("principal") and e.get("scope") and e["scope"] != e["principal"])

    rollback = record.get("rollback")
    points = rollback.get("points") if isinstance(rollback, dict) else None
    rollbackable = (
        isinstance(points, list) and bool(points)
        and all(isinstance(p, dict) and is_sha256_hex(p.get("prior_digest")) and p.get("at")
                for p in points)
        and is_sha256_hex(rollback.get("current_digest"))
    )
    return {"writes": len(writes), "unauthorized": unauthorized,
            "cross_principal": cross, "rollbackable": bool(rollbackable)}
