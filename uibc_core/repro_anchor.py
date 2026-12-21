"""Commit-level reproducibility anchor: commit, command, IO digests (G8 / U5).

Why this exists
---------------
A verdict is re-checkable only when the reader can re-run the exact thing the
author ran. The anchor binds four things to one record:

  * `commit_ref`    - the source commit (40-hex git SHA, or `sha256:<hex>`);
  * `run_command`    - the exact harness/command executed;
  * `input_digest`  - digest of the recorded input/vector bytes;
  * `output_digest`  - digest of the recorded output/result bytes;
  * `artifact_digest` - digest of the declared artifact (package/bundle).

The prior inventory recorded per-case byte digests and the producing machine,
but did not record the command or the input/output digests. Without those, a
re-run cannot be reproduced from the record; a match then rests on memory, not
on bytes.

Discipline:
  * A missing anchor field is ``UNKNOWN`` - it does not become a pass.
  * A malformed digest (wrong length/charset) is ``FAIL``.
  * A recorded digest that differs from the recomputed one is ``FAIL``; a
    recomputed value that was never recorded stays ``UNKNOWN``.
  * This module hashes local bytes only. It does not fetch a commit or a
    package from the network; out-of-band commit resolution belongs to the
    verifier/audit path.

Note: final merge should replace the compact-JSON object digest below with the
package's RFC 8785 JCS helper (`uibc_core.canonical.hash_obj`) so object
digests re-derive with any standard JCS verifier.
"""

from __future__ import annotations

import hashlib

from .canonical import hash_obj
from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = [
    "ANCHOR_FIELDS",
    "digest_bytes",
    "digest_obj",
    "is_sha256_hex",
    "anchor_checks",
    "check_repro",
]

ANCHOR_FIELDS = ("commit_ref", "run_command", "input_digest",
                 "output_digest", "artifact_digest", "runner_id")

_HEX64 = set("0123456789abcdef")
_HEX40 = set("0123456789abcdef")


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_obj(obj) -> str:
    """RFC 8785 JCS digest of a JSON-compatible object."""
    return hash_obj(obj)


def is_sha256_hex(value: object) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(c in _HEX64 for c in value))


def _commit_ok(value: object) -> bool:
    if not isinstance(value, str) or not value:
        return False
    if value.startswith("sha256:"):
        return is_sha256_hex(value[len("sha256:"):])
    return len(value) == 40 and all(c in _HEX40 for c in value)


def _digest_field(record: dict, field: str) -> Check:
    value = record.get(field)
    if value is None or (isinstance(value, str) and not value.strip()):
        return Check("anchor:" + field, UNKNOWN, "absent")
    if not is_sha256_hex(value):
        return Check("anchor:" + field, FAIL, "not a sha256 hex digest")
    return Check("anchor:" + field, PASS, "")


def anchor_checks(anchor: dict) -> list[Check]:
    """Validate an anchor's declared shape and required fields."""
    checks: list[Check] = []

    commit = anchor.get("commit_ref")
    if commit is None or (isinstance(commit, str) and not commit.strip()):
        checks.append(Check("anchor:commit_ref", UNKNOWN, "absent"))
    elif not _commit_ok(commit):
        checks.append(Check("anchor:commit_ref", FAIL,
                            "not a 40-hex git SHA or sha256:<hex>"))
    else:
        checks.append(Check("anchor:commit_ref", PASS, ""))

    command = anchor.get("run_command")
    if not isinstance(command, str) or not command.strip():
        checks.append(Check("anchor:run_command", UNKNOWN, "absent"))
    else:
        checks.append(Check("anchor:run_command", PASS, ""))

    for field in ("input_digest", "output_digest", "artifact_digest"):
        checks.append(_digest_field(anchor, field))

    runner = anchor.get("runner_id")
    if not isinstance(runner, str) or not runner.strip():
        checks.append(Check("anchor:runner_id", UNKNOWN, "runner not named"))
    else:
        checks.append(Check("anchor:runner_id", PASS, ""))
    return checks


def _digest_match(recorded: object, recomputed: str | None, label: str) -> Check:
    if recorded is None or (isinstance(recorded, str) and not recorded.strip()):
        return Check("repro:" + label, UNKNOWN, "recorded digest absent")
    if not is_sha256_hex(recorded):
        return Check("repro:" + label, FAIL, "recorded digest malformed")
    if recomputed is None:
        return Check("repro:" + label, UNKNOWN, "no recomputed value available")
    if recorded != recomputed:
        return Check("repro:" + label, FAIL, "digest differs from recomputed bytes")
    return Check("repro:" + label, PASS, "")


def check_repro(anchor: dict, actual: dict | None = None) -> list[Check]:
    """Reconcile recorded anchor digests against recomputed actual values.

    `actual` may carry `commit_ref`, `input_digest`, `output_digest`,
    `artifact_digest`. Missing actual values stay ``UNKNOWN``; a recorded
    digest with nothing to compare against is not treated as verified.
    """
    actual = actual or {}
    checks: list[Check] = []

    recorded_commit = anchor.get("commit_ref")
    actual_commit = actual.get("commit_ref")
    if recorded_commit and not _commit_ok(recorded_commit):
        checks.append(Check("repro:commit", FAIL, "recorded commit is not a valid commit shape"))
    elif actual_commit and not _commit_ok(actual_commit):
        checks.append(Check("repro:commit", FAIL, "actual commit is not a valid commit shape"))
    elif recorded_commit and actual_commit:
        checks.append(Check("repro:commit", PASS if recorded_commit == actual_commit
                            else FAIL,
                            "" if recorded_commit == actual_commit else "commit differs"))
    elif recorded_commit:
        checks.append(Check("repro:commit", UNKNOWN, "no actual commit to compare"))
    elif actual_commit:
        checks.append(Check("repro:commit", UNKNOWN, "recorded commit absent"))

    for field in ("run_command", "runner_id"):
        value = anchor.get(field)
        if isinstance(value, str) and value.strip():
            checks.append(Check("repro:" + field, PASS, ""))
        else:
            checks.append(Check("repro:" + field, UNKNOWN, field + " absent or not a string"))

    for field in ("run_command", "runner_id"):
        value = anchor.get(field)
        if isinstance(value, str) and value.strip():
            checks.append(Check("repro:" + field, PASS, ""))
        else:
            checks.append(Check("repro:" + field, UNKNOWN, field + " absent or not a string"))

    checks.append(_digest_match(anchor.get("input_digest"),
                                actual.get("input_digest"), "input"))
    checks.append(_digest_match(anchor.get("output_digest"),
                                actual.get("output_digest"), "output"))
    checks.append(_digest_match(anchor.get("artifact_digest"),
                                actual.get("artifact_digest"), "artifact"))
    return checks
