"""Offline m-of-n authorization by distinct authorized Ed25519 signatures.

This is an *independent-signature multisig* check, not a secret-shared
threshold signature scheme and not a policy engine.  A record binds one action
and one policy (threshold + authorized public keys) under a signed canonical
message; a quorum is met only when at least ``threshold`` distinct keys listed
by that policy produced valid signatures over exactly that action+policy.

The record shape is intentionally small and closed::

    {
      "schema": "uibc-authority-multisig/1",
      "action": {...},                       # any canonical JSON object
      "policy": {
        "policyId": "optional-string",
        "threshold": 2,
        "authorizedKeys": ["<64 lowercase hex Ed25519 pubkey>", ...]
      },
      "approvals": [
        {"key": "<64 lowercase hex pubkey>", "signature": "<base64 64-byte Ed25519>"},
        ...
      ]
    }

Signing message: ``b"uibc-authority-multisig/1\\x00" + JCS(signed_view)`` where
``signed_view = {schema, action, policy}``.  Approvals, policyId optionality and
key order are not outside the signed bytes: policy is canonicalized as-is.

What this does NOT do: no clock/expiry check, no revocation lookup, no proof
that the signers are honest or independent humans, no signature threshold
crypto.  Those are separate layers.
"""

from __future__ import annotations

import base64
import binascii
import re

from . import canonical, ed25519

SCHEMA = "uibc-authority-multisig/1"
REPORT_SCHEMA = "uibc-authority-multisig-report/1"
DOMAIN = b"uibc-authority-multisig/1\x00"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

__all__ = ["SCHEMA", "REPORT_SCHEMA", "DOMAIN", "signing_message", "verify_multisig"]


def signing_message(record: dict) -> bytes:
    """Domain-separated JCS bytes over schema/action/policy."""
    if not isinstance(record, dict):
        raise ValueError("record is not an object")
    view = {"schema": record.get("schema"), "action": record.get("action"),
            "policy": record.get("policy")}
    return DOMAIN + canonical.canonicalize(view)


def _key_hex(value) -> str | None:
    if not isinstance(value, str) or not _HEX64.match(value):
        return None
    try:
        raw = bytes.fromhex(value)
    except ValueError:
        return None
    return value if len(raw) == 32 else None


def _approval_sig(value) -> bytes | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        raw = base64.b64decode(value.encode("ascii"), validate=True)
    except (ValueError, TypeError, binascii.Error, UnicodeEncodeError):
        return None
    return raw if len(raw) == 64 else None


def verify_multisig(record: dict) -> dict:
    """Return a deterministic PASS/FAIL report with named reasons."""
    reasons: list[str] = []
    threshold = None
    authorized: list[str] = []
    policy_id = None
    approvals_count = 0
    valid_signers: list[str] = []
    if not isinstance(record, dict):
        return {"schema": REPORT_SCHEMA, "result": "FAIL", "reasons": ["record_not_object"],
                "threshold": None, "authorized_keys": 0, "approvals": 0, "valid_signers": 0}
    if record.get("schema") != SCHEMA:
        reasons.append("schema_invalid")
    action = record.get("action")
    policy = record.get("policy")
    if not isinstance(action, dict) or not action:
        reasons.append("action_missing_or_not_object")
    if not isinstance(policy, dict):
        reasons.append("policy_missing_or_not_object")
        policy = {}
    policy_id = policy.get("policyId")
    if policy_id is not None and (not isinstance(policy_id, str) or not policy_id):
        reasons.append("policy_id_invalid")
    threshold = policy.get("threshold")
    if isinstance(threshold, bool) or not isinstance(threshold, int) or threshold < 1:
        reasons.append("threshold_invalid")
        threshold = None
    raw_keys = policy.get("authorizedKeys")
    if not isinstance(raw_keys, list) or not raw_keys:
        reasons.append("authorized_keys_invalid")
        raw_keys = []
    seen_keys = set()
    for key in raw_keys:
        good = _key_hex(key)
        if good is None:
            reasons.append("authorized_key_invalid")
            continue
        if good in seen_keys:
            reasons.append("duplicate_authorized_key")
            continue
        seen_keys.add(good)
        authorized.append(good)
    if threshold is not None and threshold > len(authorized):
        reasons.append("threshold_exceeds_authorized_keys")
    raw_approvals = record.get("approvals")
    if not isinstance(raw_approvals, list):
        reasons.append("approvals_missing_or_not_list")
        raw_approvals = []
    approvals_count = len(raw_approvals)
    message = None
    if "schema_invalid" not in reasons and "action_missing_or_not_object" not in reasons \
            and "policy_missing_or_not_object" not in reasons:
        try:
            message = signing_message(record)
        except (TypeError, ValueError, OverflowError) as exc:
            reasons.append("signed_view_not_canonicalizable:%s" % type(exc).__name__)
    seen_signers = set()
    for i, approval in enumerate(raw_approvals):
        if not isinstance(approval, dict):
            reasons.append("approval_not_object:%d" % i)
            continue
        key = _key_hex(approval.get("key"))
        if key is None:
            reasons.append("approval_key_invalid:%d" % i)
            continue
        if key not in seen_keys:
            reasons.append("unauthorized_signer:%s" % key[:16])
            continue
        if key in seen_signers:
            reasons.append("duplicate_signer:%s" % key[:16])
            continue
        seen_signers.add(key)
        sig = _approval_sig(approval.get("signature"))
        if sig is None:
            reasons.append("approval_signature_malformed:%s" % key[:16])
            continue
        if message is not None and not ed25519.verify(bytes.fromhex(key), message, sig):
            reasons.append("invalid_signature:%s" % key[:16])
            continue
        valid_signers.append(key)
    if threshold is not None and len(valid_signers) < threshold:
        reasons.append("threshold_not_met:%d_of_%d" % (len(valid_signers), threshold))
    return {
        "schema": REPORT_SCHEMA,
        "result": "PASS" if not reasons else "FAIL",
        "reasons": reasons,
        "threshold": threshold,
        "authorized_keys": len(authorized),
        "approvals": approvals_count,
        "valid_signers": len(valid_signers),
        "policy_id": policy_id,
        "action_sha256": (canonical.hash_obj(action)
                          if isinstance(action, (dict, list, str, int, float, bool))
                          else None),
    }
