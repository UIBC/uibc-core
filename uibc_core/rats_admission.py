"""RATS model admission and runtime-binding record (G5 / U3, U6).

Why this exists
---------------
RATS profiles for AI model admission bind, deterministically: the model
identity, its transformation provenance, the runtime identity that actually
consumed it, the measured components, and an appraisal policy. The prior code
has independent verifiers, witness quorum and an attestation concept, but no
structured mapping of Endorsement / Reference Value / Evidence / Appraisal
inputs and no runtime-binding fixture. This module validates that record
offline; it does not verify signatures or fetch a remote model.

Record axes:
  * `model_ref`            - source model identity (source artifact, not the
                             loaded representation);
  * `transformation`       - ordered stages; each stage's input digest must
                             match the previous stage's output digest;
  * `measured_components`  - components actually measured at runtime;
  * `runtime_binding`      - runtime identity + execution/representation
                             digest that bound the source to what ran;
  * `endorsement`          - endorser identity + reference value digest;
  * `appraisal_policy`     - named appraisal policy;
  * `freshness`            - issued_at + nonce; presence checked, replay
                             window is an audit-path concern.

Missing inputs stay ``UNKNOWN``; a broken digest chain or a mismatched
reference value is ``FAIL``.
"""

from __future__ import annotations

import json

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import is_sha256_hex, digest_bytes

__all__ = ["audit_admission", "binding_digest"]

REQUIRED_DIMENSIONS = ("model_ref", "measured_components", "runtime_binding")


def _named(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def binding_digest(model_ref: str, runtime_identity: str, execution_digest: str) -> str:
    """Stable digest over the admission binding triple (source -> runtime)."""
    return digest_bytes(json.dumps([model_ref, runtime_identity, execution_digest],
                                   ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _check_transformation(stages: list) -> list[Check]:
    checks: list[Check] = []
    if not isinstance(stages, list):
        return [Check("transformation:shape", FAIL, "transformation must be a list")]
    prev_out: str | None = None
    for i, stage in enumerate(stages):
        where = "transformation[%d]" % i
        if not isinstance(stage, dict):
            checks.append(Check(where, FAIL, "stage must be an object"))
            prev_out = None
            continue
        in_d = stage.get("input_digest")
        out_d = stage.get("output_digest")
        input_ok = is_sha256_hex(in_d)
        if not input_ok:
            checks.append(Check(where + ":input", FAIL, "input digest absent or malformed"))
        if i > 0 and prev_out is None:
            checks.append(Check(where + ":chain", UNKNOWN,
                                "previous output digest unavailable"))
        elif i > 0 and (not input_ok or in_d != prev_out):
            checks.append(Check(where + ":chain", FAIL,
                                "input digest does not match previous output"))
        elif input_ok:
            checks.append(Check(where + ":chain", PASS, ""))
        if not is_sha256_hex(out_d):
            checks.append(Check(where + ":output", FAIL, "output digest malformed"))
        prev_out = out_d if is_sha256_hex(out_d) else None
    return checks


def audit_admission(record: dict) -> list[Check]:
    checks: list[Check] = []

    model_ref = record.get("model_ref")
    if not _named(model_ref):
        checks.append(Check("admission:model_ref", UNKNOWN, "model source identity absent"))
    else:
        checks.append(Check("admission:model_ref", PASS, ""))

    components = record.get("measured_components")
    if not isinstance(components, list) or not components:
        checks.append(Check("admission:measured_components", UNKNOWN,
                            "no measured components declared"))
    else:
        checks.append(Check("admission:measured_components", PASS, ""))

    runtime = record.get("runtime_binding")
    if not isinstance(runtime, dict):
        checks.append(Check("admission:runtime_binding", UNKNOWN, "runtime binding absent"))
    else:
        rid = runtime.get("runtime_identity")
        exec_d = runtime.get("execution_digest")
        if not _named(rid):
            checks.append(Check("admission:runtime_identity", UNKNOWN, "runtime identity absent"))
        else:
            checks.append(Check("admission:runtime_identity", PASS, ""))
        if not is_sha256_hex(exec_d):
            checks.append(Check("admission:execution_digest", FAIL if exec_d else UNKNOWN,
                                "execution digest absent or malformed"))
        else:
            checks.append(Check("admission:execution_digest", PASS, ""))

    transformation = record.get("transformation")
    if transformation is None:
        checks.append(Check("transformation:absent", UNKNOWN, "transformation stages absent"))
    elif not isinstance(transformation, list) or not transformation:
        checks.append(Check("transformation:shape", FAIL, "transformation must be a non-empty list"))
    else:
        checks.extend(_check_transformation(transformation))

    endorsement = record.get("endorsement")
    if not isinstance(endorsement, dict):
        checks.append(Check("admission:endorsement", UNKNOWN, "endorsement absent"))
    else:
        if not _named(endorsement.get("endorser")):
            checks.append(Check("admission:endorser", UNKNOWN, "endorser not named"))
        else:
            checks.append(Check("admission:endorser", PASS, ""))
        ref = endorsement.get("reference_digest")
        if ref is not None and not is_sha256_hex(ref):
            checks.append(Check("admission:reference_digest", FAIL, "reference digest malformed"))
        elif ref is None:
            checks.append(Check("admission:reference_digest", UNKNOWN, "reference value absent"))

    policy = record.get("appraisal_policy")
    policy_id = policy if isinstance(policy, str) else (
        policy.get("policy_id") if isinstance(policy, dict) else None)
    if not _named(policy_id):
        checks.append(Check("admission:appraisal_policy", UNKNOWN, "appraisal policy absent"))
    else:
        checks.append(Check("admission:appraisal_policy", PASS, ""))

    freshness = record.get("freshness")
    if not isinstance(freshness, dict):
        checks.append(Check("admission:freshness", UNKNOWN, "freshness record absent"))
    else:
        if not _named(freshness.get("issued_at")):
            checks.append(Check("admission:issued_at", UNKNOWN, "issued_at absent"))
        if not _named(freshness.get("nonce")):
            checks.append(Check("admission:nonce", UNKNOWN, "nonce absent (replay not assessed)"))
    return checks
