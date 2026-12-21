"""Signed linear receipt chain (opt-in profile `uibc-signed-chain/1`).

S17 already checks the predecessor link. This module adds the missing
signature leg for an explicit signed-chain profile, without changing the old
``verify`` verdicts or pretending every legacy envelope is signed:

    {"schema":"uibc-signed-chain/1",
     "receipts":[
       {"envelope":{"signer":"<64 hex Ed25519 pubkey>", ...},
        "signature":"<base64 64-byte Ed25519>",
        "previous_receipt_hash":"<64 lowercase hex>"}, ...]}

Signature message = ``b"uibc-signed-chain/1\\x00" + JCS({"envelope": envelope,
"previous_receipt_hash": previous_receipt_hash})``.  The signer key travels in
the envelope, so signature validity alone is only self-description; PASS also
requires every signer to be in an explicit out-of-band ``trusted_keys`` set.
Without that trust root the result is INCONCLUSIVE even if every signature
checks out.  This is still not a proof of external anchoring or truthful
content.
"""

from __future__ import annotations

import base64
import binascii
import re

from . import canonical, chain, ed25519

SCHEMA = "uibc-signed-chain/1"
REPORT_SCHEMA = "uibc-signed-chain-report/1"
DOMAIN = b"uibc-signed-chain/1\x00"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

__all__ = ["SCHEMA", "REPORT_SCHEMA", "DOMAIN", "signing_message", "verify_signed_chain"]


def signing_message(envelope: dict, previous_receipt_hash: str) -> bytes:
    if not isinstance(envelope, dict):
        raise ValueError("envelope is not an object")
    return DOMAIN + canonical.canonicalize(
        {"envelope": envelope, "previous_receipt_hash": previous_receipt_hash})


def _hex_key(value):
    return value if isinstance(value, str) and _HEX64.match(value) else None


def verify_signed_chain(doc: dict, trusted_keys: list[str] | None = None) -> dict:
    reasons: list[str] = []
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return {"schema": REPORT_SCHEMA, "result": "FAIL", "reasons": ["schema_invalid"],
                "receipts": 0, "valid_signatures": 0, "trusted_root_supplied": False}
    receipts = doc.get("receipts")
    if not isinstance(receipts, list) or not receipts:
        return {"schema": REPORT_SCHEMA, "result": "FAIL", "reasons": ["receipts_missing_or_empty"],
                "receipts": 0, "valid_signatures": 0, "trusted_root_supplied": False}
    problems, checked = chain.check_chain(doc)
    for p in problems:
        reasons.append("chain:" + p)
    trusted = []
    bad_trust = False
    if trusted_keys is not None:
        if not isinstance(trusted_keys, (list, tuple, set)):
            bad_trust = True
        else:
            for k in trusted_keys:
                good = _hex_key(k)
                if good is None:
                    bad_trust = True
                elif good not in trusted:
                    trusted.append(good)
    if bad_trust:
        reasons.append("trusted_key_invalid")
    trusted_set = set(trusted)
    valid_signatures = 0
    for i, item in enumerate(receipts):
        if not isinstance(item, dict):
            continue
        envelope = item.get("envelope")
        previous = item.get("previous_receipt_hash")
        if not isinstance(envelope, dict):
            continue
        signer = _hex_key(envelope.get("signer"))
        if signer is None:
            reasons.append("envelope_signer_invalid:%d" % i)
            continue
        sig_value = item.get("signature")
        try:
            sig = base64.b64decode(sig_value.encode("ascii"), validate=True) if isinstance(sig_value, str) else b""
        except (ValueError, TypeError, binascii.Error, UnicodeEncodeError):
            sig = b""
        if len(sig) != 64:
            reasons.append("envelope_signature_malformed:%d" % i)
            continue
        try:
            message = signing_message(envelope, previous)
        except (TypeError, ValueError, OverflowError) as exc:
            reasons.append("envelope_not_canonicalizable:%d:%s" % (i, type(exc).__name__))
            continue
        if not ed25519.verify(bytes.fromhex(signer), message, sig):
            reasons.append("envelope_signature_invalid:%d" % i)
            continue
        valid_signatures += 1
        if trusted_set and signer not in trusted_set:
            reasons.append("untrusted_signer:%d:%s" % (i, signer[:16]))
    hard_fail = bool(reasons)
    if hard_fail:
        result = "FAIL"
    elif not trusted_set:
        reasons.append("trusted_keys_not_supplied")
        result = "INCONCLUSIVE"
    else:
        result = "PASS"
    return {
        "schema": REPORT_SCHEMA,
        "result": result,
        "reasons": reasons,
        "receipts": len(receipts),
        "chain_checked": checked,
        "valid_signatures": valid_signatures,
        "trusted_root_supplied": bool(trusted_set),
        "trusted_keys": len(trusted_set),
    }
