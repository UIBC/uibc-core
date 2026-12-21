"""Signed confirmed-effect attestation (opt-in profile).

An observer asserts a concrete effect after the action. The signature binds the
observer key and the effect fields (action id, tool, target, outcome, observed
time, evidence digest). Verification can prove the assertion was made by a
trusted key and was not altered; it does not prove the observer was independent,
honest, or actually allowed to observe the external system.
"""

from __future__ import annotations

import base64
import binascii
import re

from . import canonical, ed25519

SCHEMA = "uibc-effect-attestation/1"
REPORT_SCHEMA = "uibc-effect-attestation-report/1"
DOMAIN = b"uibc-effect-attestation/1\x00"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def signing_payload(record: dict) -> bytes:
    return canonical.canonicalize({k: record[k] for k in ("schema", "observer", "effect")})


def verify_effect(record: dict, trusted_keys=None) -> dict:
    reasons = []
    out = {"schema": REPORT_SCHEMA, "result": "FAIL", "reasons": reasons,
           "trusted_root_supplied": False}
    if not isinstance(record, dict) or record.get("schema") != SCHEMA:
        reasons.append("schema_invalid")
        return out
    obs = record.get("observer")
    eff = record.get("effect")
    if not isinstance(obs, dict) or not isinstance(eff, dict):
        reasons.append("observer_or_effect_missing")
        return out
    signer = obs.get("publicKey")
    if not isinstance(signer, str) or not _HEX64.match(signer):
        reasons.append("observer_public_key_invalid")
        return out
    trusted = []
    if trusted_keys is not None:
        if not isinstance(trusted_keys, (list, tuple, set)):
            reasons.append("trusted_keys_invalid")
        else:
            for k in trusted_keys:
                if isinstance(k, str) and _HEX64.match(k):
                    if k not in trusted:
                        trusted.append(k)
                else:
                    reasons.append("trusted_key_invalid")
    try:
        sig = base64.b64decode(record.get("signature", "").encode("ascii"), validate=True)
    except (ValueError, TypeError, binascii.Error, UnicodeEncodeError):
        sig = b""
    if len(sig) != 64:
        reasons.append("signature_malformed")
    else:
        try:
            msg = DOMAIN + signing_payload(record)
            if not ed25519.verify(bytes.fromhex(signer), msg, sig):
                reasons.append("signature_invalid")
        except Exception:  # noqa: BLE001
            reasons.append("payload_not_canonicalizable")
    if eff.get("outcome") != "confirmed":
        reasons.append("outcome_not_confirmed")
    if not isinstance(eff.get("evidenceSha256"), str) or not _HEX64.match(eff["evidenceSha256"]):
        reasons.append("evidence_digest_invalid")
    for key in ("actionId", "tool", "target", "observedAt"):
        if not isinstance(eff.get(key), str) or not eff.get(key).strip():
            reasons.append("effect_%s_missing" % key)
    if trusted and signer not in trusted:
        reasons.append("untrusted_observer")
    if reasons:
        out["result"] = "FAIL"
        return out
    if not trusted:
        reasons.append("trusted_keys_not_supplied")
        out["result"] = "INCONCLUSIVE"
        return out
    out["trusted_root_supplied"] = True
    out["result"] = "PASS"
    return out
