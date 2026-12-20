"""Cross-artifact evidence chain composition seam (C11 / 证据链组合缝).

Why this exists
---------------
Independently produced proofs -- an identity attestation, a delegation receipt,
a policy decision, a transparency inclusion proof, and a human authorization --
must be bound into one order-preserving verifiable record. The statement module
(G4) and execution chain (C4) record a single artifact and a per-call chain;
this module audits the cross-artifact seam: each evidence artifact carries its
digest, reference, and predecessor link, and a broken or missing predecessor
is detectable without trusting any single artifact.

Artifact record:
  * `kind`      - one of `identity_attestation`, `delegation_receipt`,
                   `policy_decision`, `transparency_inclusion`, `human_authorization`;
  * `digest`    - declared 64-hex digest field; this module checks its shape
                   only and does not recompute it from the artifact bytes;
  * `ref`       - artifact reference/identifier;
  * `prev_ref`  - predecessor artifact ref; genesis is `root`/None/empty.

Rules:
  * missing ref/prev -> UNKNOWN; unknown kind or malformed digest -> FAIL;
  * a broken predecessor link -> FAIL;
  * this module audits the sequence's internal linkage only. It does not verify
    a signature, fetch a transparency proof, or resolve an artifact.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import is_sha256_hex

__all__ = ["EVIDENCE_KINDS", "chain_report", "audit_chain"]

GENESIS = ("root", None, "")

EVIDENCE_KINDS = (
    "identity_attestation", "delegation_receipt", "policy_decision",
    "transparency_inclusion", "human_authorization",
)


def audit_chain(artifacts: list[dict]) -> list[Check]:
    checks: list[Check] = []

    if not isinstance(artifacts, list) or not artifacts:
        return [Check("chain:nonempty", UNKNOWN, "no evidence artifacts")]

    refs: list[str] = []
    for i, artifact in enumerate(artifacts):
        where = "artifact[%d]" % i
        if not isinstance(artifact, dict):
            checks.append(Check(where, FAIL, "artifact must be an object"))
            continue

        kind = artifact.get("kind")
        if kind not in EVIDENCE_KINDS:
            checks.append(Check(where + ":kind", FAIL, "unknown kind %r" % (kind,)))

        ref = artifact.get("ref")
        if not isinstance(ref, str) or not ref.strip():
            checks.append(Check(where + ":ref", UNKNOWN, "artifact ref absent"))
        else:
            refs.append(ref)

        if not is_sha256_hex(artifact.get("digest")):
            checks.append(Check(where + ":digest", FAIL, "digest absent or malformed"))

        prev_ref = artifact.get("prev_ref")
        if i == 0:
            if prev_ref not in GENESIS:
                checks.append(Check(where + ":prev_ref", FAIL, "genesis artifact must anchor to root"))
        else:
            prev_artifact = artifacts[i - 1]
            expected = prev_artifact.get("ref") if isinstance(prev_artifact, dict) else None
            if not isinstance(expected, str) or not expected.strip():
                checks.append(Check(where + ":prev_ref", FAIL,
                                    "predecessor artifact has no valid ref"))
            elif prev_ref is None:
                checks.append(Check(where + ":prev_ref", UNKNOWN, "predecessor absent"))
            elif prev_ref != expected:
                checks.append(Check(where + ":prev_ref", FAIL,
                                    "broken link: prev_ref %r != %r" % (prev_ref, expected)))

    dup = sorted({r for r in refs if refs.count(r) > 1})
    if dup:
        checks.append(Check("chain:duplicate_ref", FAIL, "duplicate artifact ref: " + ", ".join(dup)))

    return checks


def chain_report(artifacts: list[dict]) -> dict:
    """Plain-data report: artifact count, ordered continuity, refs."""
    if not isinstance(artifacts, list) or not artifacts:
        return {"artifacts": 0, "ordered": False, "refs": []}

    refs = [a.get("ref") for a in artifacts if isinstance(a, dict)]
    checks = audit_chain(artifacts)
    ordered = not any(c.verdict != PASS for c in checks)

    return {"artifacts": len(artifacts), "ordered": bool(ordered), "refs": refs}
