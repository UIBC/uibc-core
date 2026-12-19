"""Portable memory bundle: entries, erasure tombstones, provenance (G10 / U6).

Why this exists
---------------
The memory migration module verifies four preservations (fact, attribution,
citation, version) but has no portable bundle that carries deletion tombstones
and provenance, and no probe against resurrection: a memory erased in one
copy must not be re-imported as alive. A portable cross-vendor bundle has to
carry the cells, the erasure markers and the provenance together, and the
erasure markers cannot be stripped without detection.

Bundle shape:
  * `bundle_id`, `source_ref`, `created_at` - provenance head;
  * `entries` - `{memory_id, content_digest, attribution, citation, version,
    status: alive|tombstone}`;
  * `tombstones` - `{memory_id, erased_at, reason, receipt_digest}` for
    erased facts.

Discipline:
  * missing provenance or digest -> ``UNKNOWN``;
  * duplicated memory_id, a live entry matching an erasure receipt, or a
    tombstone without its receipt -> ``FAIL``;
  * this module checks the bundle's internal consistency only. It does not
    fetch the source or prove who erased the fact; that receipt belongs to
    the erasure/verification path.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import is_sha256_hex

__all__ = ["verify_bundle", "ENTRY_FIELDS"]

ENTRY_FIELDS = ("memory_id", "content_digest", "attribution", "citation", "version")
ALIVE = "alive"
TOMBSTONE = "tombstone"


def _present(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def verify_bundle(bundle: dict) -> list[Check]:
    checks: list[Check] = []

    for field in ("bundle_id", "source_ref", "created_at"):
        if not _present(bundle.get(field)):
            checks.append(Check("provenance:" + field, UNKNOWN, "absent"))
        else:
            checks.append(Check("provenance:" + field, PASS, ""))

    entries = bundle.get("entries")
    if not isinstance(entries, list):
        return checks + [Check("entries:shape", FAIL, "entries must be a list")]

    seen: dict[str, int] = {}
    for i, entry in enumerate(entries):
        where = "entries[%d]" % i
        if not isinstance(entry, dict):
            checks.append(Check(where, FAIL, "entry must be an object"))
            continue
        mid = entry.get("memory_id")
        if not _present(mid):
            checks.append(Check(where + ":memory_id", UNKNOWN, "memory_id absent"))
        else:
            seen[mid] = seen.get(mid, 0) + 1
        if not is_sha256_hex(entry.get("content_digest")):
            checks.append(Check(where + ":content_digest", FAIL, "digest absent or malformed"))
        for field in ("attribution", "citation", "version"):
            if entry.get(field) is None or (isinstance(entry.get(field), str) and not entry[field].strip()):
                checks.append(Check(where + ":" + field, UNKNOWN, "preservation field absent"))
        status = entry.get("status")
        if status is None:
            checks.append(Check(where + ":status", UNKNOWN, "entry status absent"))
        elif status not in (ALIVE, TOMBSTONE):
            checks.append(Check(where + ":status", FAIL, "unknown status %r" % (status,)))

    dup = sorted(m for m, n in seen.items() if n > 1)
    if dup:
        checks.append(Check("entries:duplicate_id", FAIL, "duplicate memory_id: " + ", ".join(dup)))

    tombstones = bundle.get("tombstones", [])
    if not isinstance(tombstones, list):
        checks.append(Check("tombstones:shape", FAIL, "tombstones must be a list"))
        tombstones = []

    erased = {}
    for i, tomb in enumerate(tombstones):
        where = "tombstones[%d]" % i
        if not isinstance(tomb, dict):
            checks.append(Check(where, FAIL, "tombstone must be an object"))
            continue
        mid = tomb.get("memory_id")
        if not _present(mid):
            checks.append(Check(where + ":memory_id", UNKNOWN, "memory_id absent"))
        else:
            erased[mid] = erased.get(mid, 0) + 1
        if not _present(tomb.get("erased_at")):
            checks.append(Check(where + ":erased_at", UNKNOWN, "erased_at absent"))
        if not _present(tomb.get("reason")):
            checks.append(Check(where + ":reason", UNKNOWN, "erasure reason absent"))
        if not is_sha256_hex(tomb.get("receipt_digest")):
            checks.append(Check(where + ":receipt", FAIL, "erasure receipt digest absent or malformed"))

    dup_t = sorted(m for m, n in erased.items() if n > 1)
    if dup_t:
        checks.append(Check("tombstones:duplicate_id", FAIL, "duplicate tombstone: " + ", ".join(dup_t)))

    # Resurrection probe: a live entry must not match an erasure receipt.
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if entry.get("status") == ALIVE and entry.get("memory_id") in erased:
            checks.append(Check("resurrection:" + str(entry.get("memory_id")), FAIL,
                                "live entry matches an erasure receipt"))
    return checks
