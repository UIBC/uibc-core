"""Evidence-method annotation: who ran it, and how (G7 / U1, U5).

Why this exists
---------------
A result is not a verdict until the reader can tell *who produced it* and *how*.
Upstream threads split evidence into:

  * **self_run** - the author/operator ran the harness themselves; same-author
    output, which MUST NOT be recorded as an independent outsider result.
  * **outsider_run** - an unrelated third party ran a clean harness; this is
    the only grade that supports an outsider-replication claim.
  * **source_inspection** - a reader examined source/pinned bytes and did not
    execute anything; an inspection cannot carry a runtime verdict.
  * **harness_run** - a harness was executed (operator recorded); the channel
    is runtime, but the runner identity still has to be named.

The failure this module refuses: a package that says "verified" while leaving
the method blank, or labels a self run as an outsider run. Missing method or
missing provenance is ``UNKNOWN``, never a pass; a method outside the known
vocabulary is ``FAIL``.

Scope: this module annotates and gates the *label* only. It does not contact
any third party and does not certify independence; an ``outsider_run`` record
still has to be backed by an unrelated, named, raw-result receipt under the
gate's G5 discipline.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = [
    "METHODS",
    "SELF_RUN",
    "OUTSIDER_RUN",
    "SOURCE_INSPECTION",
    "HARNESS_RUN",
    "OUTSIDER_ELIGIBLE",
    "validate",
    "report",
]

SELF_RUN = "self_run"
OUTSIDER_RUN = "outsider_run"
SOURCE_INSPECTION = "source_inspection"
HARNESS_RUN = "harness_run"

METHODS = (SELF_RUN, OUTSIDER_RUN, SOURCE_INSPECTION, HARNESS_RUN)

# Only this grade may support an outsider-replication claim.
OUTSIDER_ELIGIBLE = {OUTSIDER_RUN}

# Fields a method requires, and what they mean.
_REQUIRED = {
    SELF_RUN: (("runner_id", "the self operator who ran it"),),
    OUTSIDER_RUN: (("runner_id", "the unrelated third party who ran it"),),
    SOURCE_INSPECTION: (("source_ref", "the pinned source/pin/artifact inspected"),),
    HARNESS_RUN: (("run_command", "the harness command that was executed"),),
}

# Provenance channel: was anything executed?
_RUNTIME_CHANNEL = {SELF_RUN, OUTSIDER_RUN, HARNESS_RUN}


def _check_field(record: dict, method: str, field: str, note: str) -> Check | None:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        return Check("method:" + method + ":" + field, UNKNOWN, "required field absent: " + note)
    return None


def validate(record: dict) -> list[Check]:
    """Validate one evidence-method record.

    Returns checks ordered: method vocabulary first, then required fields,
    then the outsider-claim consistency. A blank method is ``UNKNOWN``; an
    unknown vocabulary string is ``FAIL``.
    """
    checks: list[Check] = []
    method = record.get("method")

    if method is None:
        checks.append(Check("method:vocabulary", UNKNOWN, "evidence method absent"))
        return checks
    if method not in METHODS:
        checks.append(Check("method:vocabulary", FAIL, "unknown method: %r" % (method,)))
        return checks

    for field, note in _REQUIRED[method]:
        c = _check_field(record, method, field, note)
        if c is not None:
            checks.append(c)

    runner = record.get("runner_id")
    # Consistency: a self run must not be dressed as an outsider run.
    claimed_outsider = record.get("claims_outsider") is True
    if claimed_outsider and method != OUTSIDER_RUN:
        checks.append(
            Check("method:outsider-claim", FAIL,
                  "claims outsider result but method is %s" % method))
    elif claimed_outsider and runner is None:
        checks.append(Check("method:outsider-runner", UNKNOWN,
                            "outsider run does not name the third party"))

    if not checks:
        checks.append(Check("method:" + method, PASS, ""))
    return checks


def report(record: dict) -> dict:
    """Plain-data report for a record: eligibility, channel, limitations.

    ``eligible_for_outsider_claim`` is True only for a named ``outsider_run``.
    ``runtime`` marks whether the record claims an executed channel.
    ``limitations`` names what the record does NOT prove, so a reader cannot
    read an inspection or a self run as an independent runtime result.
    """
    method = record.get("method")
    method_ok = isinstance(method, str) and method in METHODS
    runner = record.get("runner_id")
    eligible = (method_ok and method in OUTSIDER_ELIGIBLE
                and isinstance(runner, str) and bool(runner.strip()))
    runtime = method in _RUNTIME_CHANNEL if method_ok else False

    limitations: list[str] = []
    if method == SELF_RUN:
        limitations.append("same-author self run; not an independent outsider result")
    elif method == SOURCE_INSPECTION:
        limitations.append("source inspection only; no harness was executed")
    elif method == HARNESS_RUN:
        limitations.append("harness executed; runner identity must still be independently attested")
    elif method == OUTSIDER_RUN:
        limitations.append("outsider grade; still requires an unrelated, named, raw-result receipt")
    else:
        limitations.append("method absent or unknown; no claim should be drawn from this record")

    return {
        "method": method,
        "method_known": method_ok,
        "eligible_for_outsider_claim": eligible,
        "runtime_channel": runtime,
        "runner_id": record.get("runner_id"),
        "source_ref": record.get("source_ref"),
        "run_command": record.get("run_command"),
        "limitations": limitations,
    }
