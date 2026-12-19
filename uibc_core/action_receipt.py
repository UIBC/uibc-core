"""Action receipt bundle: intent, decision, observed result (C6 / 动作回执包).

Why this exists
---------------
Governance receipts (APS, SCITT agent action receipts, EP authorization
receipts, governance envelopes) bundle three recorded sections under one
receipt: the policy intent (what was asked and under which policy), the policy
decision, and the enforcement boundary's observed result. A bundled receipt
must be checkable for omission: a section sealed but empty is a FAIL, and a
receipt must not assert unsupported conclusions (the action was correct/safe,
inputs were complete, an approver authorized this exact action, a downstream
effect succeeded).

Receipt record:
  * `receipt_id`     - stable receipt identifier;
  * `intent`         - `{action_ref, policy_ref, approver}`;
  * `decision`       - `{policy_id, verdict}`;
  * `result`         - `{observed_ref, outcome}`;
  * `parent_receipts` - referenced predecessor receipt ids;
  * `payload_digest`  - declared 64-hex digest field; this module checks its
    shape only and does not recompute it from the sections;
  * `overreach`      - list of unsupported assertions this receipt makes.

Discipline:
  * a missing section/field -> UNKNOWN;
  * an empty sealed section, malformed digest, or unsupported assertion -> FAIL;
  * this module audits structural completeness and declared fields only. A
    64-hex `payload_digest` is not evidence that the three sections are bound
    to that digest. It does not verify a signature, fetch a policy, or prove an
    external effect occurred.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import is_sha256_hex

__all__ = ["receipt_report", "audit_receipt"]

RECORD_SECTIONS = ("intent", "decision", "result")

# Conclusions a receipt must not assert about itself.
UNSUPPORTED_CLAIMS = (
    "action_correct", "action_safe", "inputs_complete",
    "approver_authorized_action", "external_effect_succeeded",
)


def audit_receipt(receipt: dict) -> list[Check]:
    checks: list[Check] = []

    if not isinstance(receipt, dict):
        return [Check("receipt:shape", UNKNOWN, "receipt is not a record")]

    if not receipt.get("receipt_id"):
        checks.append(Check("receipt:id", UNKNOWN, "receipt id absent"))

    sections = {name: receipt.get(name) for name in RECORD_SECTIONS}
    for name, section in sections.items():
        if not isinstance(section, dict):
            checks.append(Check("receipt:" + name, UNKNOWN, "section absent"))
            continue
        if not section:
            checks.append(Check("receipt:" + name, FAIL, "sealed section is empty"))

    intent = sections["intent"] if isinstance(sections["intent"], dict) else {}
    for field in ("action_ref", "policy_ref", "approver"):
        if not intent.get(field):
            checks.append(Check("intent:" + field, UNKNOWN, field + " absent"))
        else:
            checks.append(Check("intent:" + field, PASS, ""))

    decision = sections["decision"] if isinstance(sections["decision"], dict) else {}
    verdict = decision.get("verdict")
    if verdict is None:
        checks.append(Check("decision:verdict", UNKNOWN, "decision verdict absent"))
    elif not isinstance(verdict, str) or not verdict.strip():
        checks.append(Check("decision:verdict", FAIL, "verdict must be a non-empty string"))
    else:
        checks.append(Check("decision:verdict", PASS, ""))
    if not decision.get("policy_id"):
        checks.append(Check("decision:policy_id", UNKNOWN, "policy id absent"))

    result = sections["result"] if isinstance(sections["result"], dict) else {}
    if not result.get("observed_ref"):
        checks.append(Check("result:observed_ref", UNKNOWN, "observed reference absent"))
    if not result.get("outcome"):
        checks.append(Check("result:outcome", UNKNOWN, "observed outcome absent"))

    parents = receipt.get("parent_receipts")
    if parents is None:
        checks.append(Check("receipt:parents", UNKNOWN, "parent receipts absent"))
    elif not isinstance(parents, list):
        checks.append(Check("receipt:parents", FAIL, "parent receipts must be a list"))
    elif any(not isinstance(p, str) or not p.strip() for p in parents):
        checks.append(Check("receipt:parents", FAIL, "parent receipt id malformed"))

    if not is_sha256_hex(receipt.get("payload_digest")):
        checks.append(Check("receipt:digest", FAIL, "payload digest absent or malformed"))
    else:
        checks.append(Check("receipt:digest", PASS, ""))

    overreach = receipt.get("overreach")
    if overreach is None:
        overreach = []
    if not isinstance(overreach, list):
        checks.append(Check("receipt:overreach", FAIL, "overreach must be a list"))
        overreach = []
    elif any(not isinstance(c, str) or not c.strip() for c in overreach):
        checks.append(Check("receipt:overreach", FAIL, "overreach entries must be strings"))
    bad = [c.strip().lower() for c in overreach if isinstance(c, str)
           and c.strip().lower() in UNSUPPORTED_CLAIMS]
    if bad:
        checks.append(Check("receipt:overreach", FAIL,
                            "unsupported assertions: " + ", ".join(bad)))

    return checks


def receipt_report(receipt: dict) -> dict:
    """Plain-data report: structural completeness and any overreach claim.

    ``sections_bound`` means the structural audit produced no UNKNOWN/FAIL;
    it is not a cryptographic binding verdict (payload_digest is shape-only).
    """
    if not isinstance(receipt, dict):
        return {"sections_bound": False, "overreach": []}

    checks = audit_receipt(receipt)
    sections_bound = bool(checks) and all(c.verdict == PASS for c in checks)
    raw = receipt.get("overreach")
    overreach = [c.strip().lower() for c in raw if isinstance(c, str)
                 and c.strip().lower() in UNSUPPORTED_CLAIMS] if isinstance(raw, list) else []
    return {"sections_bound": sections_bound, "overreach": overreach}
