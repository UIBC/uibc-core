"""Cross-standard concept mapping table (G14 / U2).

Why this exists
---------------
An internal concept only earns standard weight once its mapping to an external
term is explicit: what the UIBC concept is called in DID/VC/HTTP authz/RATS/
SCITT, which adapter or module carries it, and whether the mapping has been
verified, merely aligned, or not assessed yet. This module audits the mapping
table and refuses to leave an unassessed row without a reason.

Row:
  * `uibc_concept`  - internal concept name;
  * `standard_term` - term in the external standard;
  * `standard_ref`  - reference (draft RFC / section / scheme);
  * `adapter_module` - local module that carries the concept;
  * `status`       - `verified` / `aligned` / `not_assessed`;
  * `reason_code`  - required when status is `not_assessed`.

Rules: missing concept/term/ref -> ``UNKNOWN``; unknown status or duplicated
concept -> ``FAIL``; unknown adapter module -> ``UNKNOWN`` (not asserted).
"""

from __future__ import annotations

from .release_gate import FAIL, UNKNOWN, Check

__all__ = ["STATUSES", "audit_mapping", "lookup"]

STATUSES = ("verified", "aligned", "not_assessed")

KNOWN_ADAPTERS = {
    "identity_adapter",
    "workload_identity",
    "sd_jwt",
    "delegation_propagation",
    "sponsor_bond",
    "statement_identity",
    "rats_admission",
    "statement_vector",
}


def audit_mapping(rows: list[dict]) -> list[Check]:
    checks: list[Check] = []
    seen: set[str] = set()

    if not isinstance(rows, list):
        return [Check("rows:shape", FAIL, "mapping rows must be a list")]

    for i, row in enumerate(rows):
        where = "row[%d]" % i
        if not isinstance(row, dict):
            checks.append(Check(where, FAIL, "row must be an object"))
            continue

        concept = row.get("uibc_concept")
        if not (isinstance(concept, str) and concept.strip()):
            checks.append(Check(where + ":concept", UNKNOWN, "uibc concept absent"))
        elif concept in seen:
            checks.append(Check(where + ":concept", FAIL, "duplicate concept " + concept))
        else:
            seen.add(concept)

        for field in ("standard_term", "standard_ref"):
            if not (isinstance(row.get(field), str) and row[field].strip()):
                checks.append(Check(where + ":" + field, UNKNOWN, "absent"))

        status = row.get("status")
        if status not in STATUSES:
            checks.append(Check(where + ":status", FAIL, "unknown status %r" % (status,)))

        if status == "not_assessed":
            if not (isinstance(row.get("reason_code"), str) and row["reason_code"].strip()):
                checks.append(Check(where + ":reason", UNKNOWN, "not_assessed needs reason_code"))

        adapter = row.get("adapter_module")
        if adapter is None or (isinstance(adapter, str) and not adapter.strip()):
            if status in ("verified", "aligned"):
                checks.append(Check(where + ":adapter", UNKNOWN,
                                    "verified/aligned mapping needs a named adapter"))
        elif not isinstance(adapter, str):
            checks.append(Check(where + ":adapter", FAIL,
                                "adapter module must be a string"))
        elif adapter not in KNOWN_ADAPTERS:
            checks.append(Check(where + ":adapter", UNKNOWN,
                                "adapter module not in known set: " + str(adapter)))
    return checks


def lookup(rows: list[dict], concept: str) -> dict | None:
    """Return the mapping row for an internal concept, or None."""
    for row in rows:
        if isinstance(row, dict) and row.get("uibc_concept") == concept:
            return row
    return None
