"""Execution-record hash chain and principal-link digest (C4 / 执行记录链).

Why this exists
---------------
An execution-evidence record (draft-thaha-scitt-agent-execution-evidence) binds
registered identity, declared capability, risk assessment and supervised status
to a per-call hash-chained record, and links a record to its delegated
principal through a Principal Link digest. The prior anchor module (G8) records
a commit-level reproducibility anchor; the delegation module (G12) narrows
scope across hops. Neither carries the per-execution record chain: predecessor
linkage, cross-operator Principal Link digest, and a fork/break probe.

Record:
  * `record_id`     - stable per-record identifier;
  * `subject`       - acting principal the record names;
  * `principal_link` - declared 64-hex digest field for the delegated subject;
                       shape is checked, not recomputed from external records;
  * `prev_ref`      - predecessor record id; genesis is `root`/None/empty;
  * `action_ref`    - reference to the attested action;
  * `content_digest`- declared 64-hex digest of the recorded call payload;
                       shape is checked, not recomputed here.

Rules:
  * missing record_id / subject / action_ref -> UNKNOWN;
  * a broken predecessor link or a duplicated record id -> FAIL;
  * malformed Principal Link or content digest -> FAIL;
  * this module checks the chain's internal linkage only. It does not verify a
    signature, fetch an attestation, or resolve a cross-operator record.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import is_sha256_hex

__all__ = ["chain_report", "check_chain"]

GENESIS = ("root", None, "")


def check_chain(records: list[dict]) -> list[Check]:
    checks: list[Check] = []

    if not isinstance(records, list) or not records:
        return [Check("chain:nonempty", UNKNOWN, "no execution records")]

    seen: dict[str, int] = {}
    ids: list[str] = []

    for i, record in enumerate(records):
        where = "record[%d]" % i
        if not isinstance(record, dict):
            checks.append(Check(where, FAIL, "record must be an object"))
            continue

        rid = record.get("record_id")
        if not isinstance(rid, str) or not rid.strip():
            checks.append(Check(where + ":record_id", UNKNOWN, "record id absent"))
        else:
            seen[rid] = seen.get(rid, 0) + 1
            ids.append(rid)

        if not record.get("subject"):
            checks.append(Check(where + ":subject", UNKNOWN, "subject absent"))
        if not record.get("action_ref"):
            checks.append(Check(where + ":action_ref", UNKNOWN, "action reference absent"))

        if not is_sha256_hex(record.get("principal_link")):
            checks.append(Check(where + ":principal_link", FAIL,
                                "Principal Link digest absent or malformed"))
        if not is_sha256_hex(record.get("content_digest")):
            checks.append(Check(where + ":content_digest", FAIL,
                                "content digest absent or malformed"))

        # Predecessor linkage.
        prev_ref = record.get("prev_ref")
        if i == 0:
            if prev_ref not in GENESIS:
                checks.append(Check(where + ":prev_ref", FAIL,
                                    "genesis record must anchor to root"))
        else:
            prev_rec = records[i - 1]
            expected = prev_rec.get("record_id") if isinstance(prev_rec, dict) else None
            if not isinstance(expected, str) or not expected.strip():
                checks.append(Check(where + ":prev_ref", FAIL,
                                    "predecessor record has no valid record_id"))
            elif prev_ref is None:
                checks.append(Check(where + ":prev_ref", UNKNOWN, "predecessor absent"))
            elif prev_ref != expected:
                checks.append(Check(where + ":prev_ref", FAIL,
                                    "broken link: prev_ref %r != %r" % (prev_ref, expected)))

    dup = sorted(r for r, n in seen.items() if n > 1)
    if dup:
        checks.append(Check("chain:duplicate_id", FAIL, "duplicate record id: " + ", ".join(dup)))

    return checks


def chain_report(records: list[dict]) -> dict:
    """Plain-data report: length, continuous linkage, and record ids."""
    if not isinstance(records, list) or not records:
        return {"records": 0, "continuous": False, "record_ids": []}

    ids = [r.get("record_id") for r in records if isinstance(r, dict)]
    checks = check_chain(records)
    continuous = not any(c.verdict != PASS for c in checks)

    return {"records": len(records), "continuous": bool(continuous), "record_ids": ids}
