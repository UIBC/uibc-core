"""Offline-verifiable execution boundary constraints (C9 / 离线可执行边界).

Why this exists
---------------
Agent identity certificates and capability tokens carry an offline-verifiable
execution boundary: an allowed IP/network range, a validity window, and the
operations/resources the delegation reaches. The delegation module already
narrows expiry and budget; this module checks the remaining boundary axes:
network source, time window, and resource scope.

Boundary record:
  * `agent_id`         - delegating agent identifier;
  * `allowed_ips`      - allowed source addresses (exact match here; CIDR
                         expansion deferred to the verifier/network path);
  * `time_window`      - `{not_before, not_after}` ISO-8601 UTC strings;
  * `allowed_resources`- permitted resource identifiers;
  * `current`          - `{source_ip, at, resource}` observed at enforcement.

Rules:
  * an absent boundary list/window -> UNKNOWN;
  * the observed source/time/resource outside the recorded boundary -> FAIL;
  * time bounds are parsed as ISO-8601 instants; string comparison is not used;
  * it does not resolve a network range, verify a clock, or fetch a resource
    policy.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = ["boundary_report", "audit_boundary"]


def _in_list(value: object, allowed: object) -> bool:
    return (isinstance(value, str) and bool(value.strip())
            and isinstance(allowed, list)
            and all(isinstance(v, str) and v.strip() for v in allowed)
            and value in allowed)


def _timestamp(value: object) -> datetime | None:
    """Parse an ISO-8601 instant, treating a missing offset as UTC."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def audit_boundary(record: dict) -> list[Check]:
    checks: list[Check] = []

    if not isinstance(record, dict):
        return [Check("boundary:shape", UNKNOWN, "boundary record is not a record")]

    if not record.get("agent_id"):
        checks.append(Check("boundary:agent", UNKNOWN, "agent id absent"))

    current = record.get("current") if isinstance(record.get("current"), dict) else {}

    # Network source.
    allowed_ips = record.get("allowed_ips")
    if not isinstance(allowed_ips, list) or not allowed_ips:
        checks.append(Check("boundary:ip", UNKNOWN, "allowed ip set absent"))
    elif not current.get("source_ip"):
        checks.append(Check("boundary:ip", UNKNOWN, "current source ip absent"))
    elif current["source_ip"] not in allowed_ips:
        checks.append(Check("boundary:ip", FAIL, "source outside allowed set"))
    else:
        checks.append(Check("boundary:ip", PASS, ""))

    # Validity window.
    window = record.get("time_window") if isinstance(record.get("time_window"), dict) else {}
    not_before, not_after = window.get("not_before"), window.get("not_after")
    now = current.get("at")
    start, end, at = _timestamp(not_before), _timestamp(not_after), _timestamp(now)
    if start is None or end is None or at is None:
        checks.append(Check("boundary:time", UNKNOWN, "time window or current time absent"))
    elif at < start or at > end:
        checks.append(Check("boundary:time", FAIL, "current time outside validity window"))
    else:
        checks.append(Check("boundary:time", PASS, ""))

    # Resource scope.
    allowed_resources = record.get("allowed_resources")
    if not isinstance(allowed_resources, list) or not allowed_resources:
        checks.append(Check("boundary:resource", UNKNOWN, "allowed resources absent"))
    elif not current.get("resource"):
        checks.append(Check("boundary:resource", UNKNOWN, "current resource absent"))
    elif current["resource"] not in allowed_resources:
        checks.append(Check("boundary:resource", FAIL, "resource outside allowed set"))
    else:
        checks.append(Check("boundary:resource", PASS, ""))

    return checks


def boundary_report(record: dict) -> dict:
    """Plain-data report: whether the observed source/time/resource stay in boundary."""
    if not isinstance(record, dict):
        return {"within_boundary": False}

    current = record.get("current") if isinstance(record.get("current"), dict) else {}
    window = record.get("time_window") if isinstance(record.get("time_window"), dict) else {}
    start, end, at = (
        _timestamp(window.get("not_before")),
        _timestamp(window.get("not_after")),
        _timestamp(current.get("at")),
    )
    within = (
        _in_list(current.get("source_ip"), record.get("allowed_ips"))
        and _in_list(current.get("resource"), record.get("allowed_resources"))
        and start is not None and end is not None and at is not None
        and start <= at <= end
    )
    return {"within_boundary": bool(within)}
