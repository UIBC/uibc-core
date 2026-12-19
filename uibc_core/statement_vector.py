"""Multi-dimensional transparent statement vector and CoRIM/EAR projection (G13 / U6).

Why this exists
---------------
Transparency metadata (TMIF-style) carries a multi-dimensional claim vector:
build-time provenance, a runtime behavior chain, endorsements, and an
independent witness set, then projects those dimensions into CoRIM/EAR-style
records. The prior code has witness quorum, transparent log and neutral
anchor, but no dimensional vector schema and no projection reconciliation
that catches a projection pointing at a dimension the statement never made.

Vector record:
  * `statement_id`             - stable statement identifier;
  * `dimensions.build_provenance` - source/build provenance claims;
  * `dimensions.runtime_chain` - recorded runtime behavior chain;
  * `dimensions.endorsement`   - endorsement reference;
  * `dimensions.witnesses`     - `{attesters: [id], quorum: n}`;
  * `projection.corim` / `projection.ear` - dimension references projected
    into those formats.

Rules:
  * a required dimension missing -> ``UNKNOWN``;
  * duplicate attesters, fewer attesters than quorum, or a phantom projection
    reference -> ``FAIL``;
  * projection is format mapping only; this module does not build CoRIM/EAR
    bytes or verify signatures.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = ["REQUIRED_DIMENSIONS", "audit_vector"]

REQUIRED_DIMENSIONS = ("build_provenance", "runtime_chain")
KNOWN_DIMENSIONS = REQUIRED_DIMENSIONS + ("endorsement", "witnesses")


def audit_vector(vector: dict) -> list[Check]:
    checks: list[Check] = []

    sid = vector.get("statement_id")
    if not (isinstance(sid, str) and sid.strip()):
        checks.append(Check("vector:statement_id", UNKNOWN, "statement_id absent"))
    else:
        checks.append(Check("vector:statement_id", PASS, ""))

    dimensions = vector.get("dimensions")
    if not isinstance(dimensions, dict):
        return checks + [Check("vector:dimensions", FAIL, "dimensions must be an object")]

    for dim in REQUIRED_DIMENSIONS:
        value = dimensions.get(dim)
        if not isinstance(value, dict) or not value:
            checks.append(Check("vector:" + dim, UNKNOWN, "required dimension absent"))
        else:
            checks.append(Check("vector:" + dim, PASS, ""))

    endorsement = dimensions.get("endorsement")
    if endorsement is not None:
        if isinstance(endorsement, dict) and endorsement.get("endorser"):
            checks.append(Check("vector:endorsement", PASS, ""))
        else:
            checks.append(Check("vector:endorsement", UNKNOWN, "endorsement not named"))

    witnesses = dimensions.get("witnesses")
    if isinstance(witnesses, dict):
        attesters = witnesses.get("attesters", [])
        attesters_ok = False
        if not isinstance(attesters, list):
            checks.append(Check("vector:attesters", FAIL, "attesters must be a list"))
            attesters = []
        elif not attesters:
            checks.append(Check("vector:attesters", UNKNOWN, "no attesters declared"))
        elif any(not isinstance(a, str) or not a.strip() for a in attesters):
            checks.append(Check("vector:attesters", FAIL, "attester ids must be non-empty strings"))
        else:
            if len(set(attesters)) != len(attesters):
                checks.append(Check("vector:attesters", FAIL, "duplicate attester id"))
            else:
                attesters_ok = True
                checks.append(Check("vector:attesters", PASS, ""))
        quorum = witnesses.get("quorum")
        if not isinstance(quorum, int) or isinstance(quorum, bool) or quorum < 1:
            checks.append(Check("vector:quorum", FAIL, "quorum must be a positive integer"))
        elif attesters_ok and quorum > len(attesters):
            checks.append(Check("vector:quorum", FAIL,
                                "attesters %d below quorum %d" % (len(attesters), quorum)))
        elif attesters_ok:
            checks.append(Check("vector:quorum", PASS, ""))
    elif witnesses is not None:
        checks.append(Check("vector:witnesses", FAIL, "witnesses must be an object"))

    declared = set(dimensions.keys())
    projection = vector.get("projection", {})
    if not isinstance(projection, dict):
        checks.append(Check("vector:projection", FAIL, "projection must be an object"))
        projection = {}
    for fmt, refs in projection.items():
        if not isinstance(refs, list):
            checks.append(Check("projection:" + fmt, FAIL, "refs must be a list"))
            continue
        malformed = [r for r in refs if not isinstance(r, str) or not r.strip()]
        if malformed:
            checks.append(Check("projection:" + fmt + ":refs", FAIL,
                                "projection references must be non-empty strings"))
        phantom = [r for r in refs if isinstance(r, str) and r not in declared]
        if phantom:
            checks.append(Check("projection:" + fmt + ":phantom", FAIL,
                                "phantom projection references: " + ", ".join(phantom)))
        elif refs and not malformed:
            checks.append(Check("projection:" + fmt, PASS, ""))
    return checks
