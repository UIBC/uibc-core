"""Build-provenance four-tuple binding (C5 / 供应链来源四元组).

Why this exists
---------------
Supply-chain provenance references (in-toto / SLSA / Sigstore, and model-artifact
bindings such as MLSign) bind a built artifact to four named pointers: the
executable/artifact hash, the SBOM digest, an SLSA provenance pointer, and a
supply-chain pointer. The existing supply module judges record-level provenance;
this skeleton audits that the four-tuple is present and internally shaped, so a
release cannot cite a single green CI run as supply-chain trust.

Tuple fields:
  * `executable_hash`      - digest of the built executable/artifact (sha256 hex);
  * `sbom_digest`          - digest of the SBOM (sha256 hex);
  * `slsa_pointer`         - reference to the SLSA provenance statement;
  * `supply_chain_pointer` - reference to the broader supply-chain record.

Rules:
  * absent digest/pointer -> UNKNOWN (evidence missing, not permission);
  * malformed digest -> FAIL;
  * this module checks the four-tuple's shape and presence only. It does not
    fetch a provenance statement, verify a signature, or resolve a pointer.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import is_sha256_hex

__all__ = ["provenance_report", "audit_provenance"]

_DIGEST_FIELDS = ("executable_hash", "sbom_digest")
_POINTER_FIELDS = ("slsa_pointer", "supply_chain_pointer")


def audit_provenance(record: dict) -> list[Check]:
    checks: list[Check] = []

    if not isinstance(record, dict):
        return [Check("record:shape", UNKNOWN, "provenance record is not a record")]

    for field in _DIGEST_FIELDS:
        digest = record.get(field)
        if digest is None:
            checks.append(Check("provenance:" + field, UNKNOWN, "digest absent"))
        elif not is_sha256_hex(digest):
            checks.append(Check("provenance:" + field, FAIL, "digest malformed"))
        else:
            checks.append(Check("provenance:" + field, PASS, ""))

    for field in _POINTER_FIELDS:
        pointer = record.get(field)
        if not isinstance(pointer, str) or not pointer.strip():
            checks.append(Check("provenance:" + field, UNKNOWN, "pointer absent"))
        else:
            checks.append(Check("provenance:" + field, PASS, ""))

    builder = record.get("builder")
    if not isinstance(builder, str) or not builder.strip():
        checks.append(Check("provenance:builder", UNKNOWN, "builder not named"))
    else:
        checks.append(Check("provenance:builder", PASS, ""))

    return checks


def provenance_report(record: dict) -> dict:
    """Plain-data report: present tuple count and whether the four-tuple binds."""
    if not isinstance(record, dict):
        return {"tuple_present": 0, "bound": False}

    present = 0
    for field in _DIGEST_FIELDS:
        if is_sha256_hex(record.get(field)):
            present += 1
    for field in _POINTER_FIELDS:
        if isinstance(record.get(field), str) and record[field].strip():
            present += 1

    builder = record.get("builder")
    bound = present == 4 and isinstance(builder, str) and bool(builder.strip())
    return {"tuple_present": present, "bound": bool(bound)}
