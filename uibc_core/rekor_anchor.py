"""Offline Rekor entry inclusion check for an external anchor.

Recomputes the RFC 6962 inclusion path over the base64-decoded entry body,
requires the checkpoint root to match that path, verifies the signed note with a
caller-supplied Rekor log public key, and (when given) requires the body's
``hashedrekord`` digest to equal the anchored file SHA256.  No network access.
Checkpoint signature verification uses the optional ``cryptography`` package.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json

REPORT_SCHEMA = "uibc-rekor-anchor-report/1"
__all__ = ["REPORT_SCHEMA", "verify_entry", "leaf_hash", "fold", "checkpoint_root"]


def leaf_hash(body: bytes) -> bytes:
    return hashlib.sha256(b"\x00" + body).digest()


def fold(leaf: bytes, index: int, size: int, path: list[bytes]) -> bytes:
    fn, sn, root = index, size - 1, leaf
    for p in path:
        if fn % 2 == 1 or fn == sn:
            root = hashlib.sha256(b"\x01" + p + root).digest()
            while fn % 2 == 0 and fn != 0:
                fn >>= 1
                sn >>= 1
        else:
            root = hashlib.sha256(b"\x01" + root + p).digest()
        fn >>= 1
        sn >>= 1
    return root


def checkpoint_root(checkpoint: str):
    lines = checkpoint.replace("\r\n", "\n").strip().splitlines()
    if len(lines) < 3:
        raise ValueError("checkpoint has fewer than three lines")
    return lines[0].strip(), int(lines[1].strip()), base64.b64decode(lines[2].strip()).hex()


def _entry_from(data):
    if isinstance(data, dict):
        if "verification" in data:
            return data
        if data:
            first = next(iter(data.values()))
            if isinstance(first, dict) and "verification" in first:
                return first
    return None


def _checkpoint_signature(checkpoint: str, key_pem: bytes):
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
    except ImportError:
        return None, "cryptography_not_installed"
    try:
        key = load_pem_public_key(key_pem)
        if not isinstance(key, ec.EllipticCurvePublicKey):
            return False, "log_key_is_not_ec"
        text = checkpoint.replace("\r\n", "\n")
        lines = text.split("\n")
        first = next((i for i, line in enumerate(lines) if line.startswith("\u2014 ")), None)
        if first is None:
            return False, "checkpoint_has_no_signature_line"
        body = "\n".join(lines[:first])
        if not body.endswith("\n"):
            body += "\n"
        body_b = body.encode()
        for line in lines[first:]:
            if not line.startswith("\u2014 "):
                continue
            rest = line[2:]
            _, _, b64 = rest.partition(" ")
            raw = base64.b64decode(b64.strip())
            if len(raw) < 5:
                continue
            try:
                key.verify(raw[4:], body_b, ec.ECDSA(hashes.SHA256()))
                return True, ""
            except Exception:  # noqa: BLE001
                continue
        return False, "checkpoint_signature_invalid"
    except Exception as exc:  # noqa: BLE001
        return False, "checkpoint_signature_error:%s" % type(exc).__name__


def verify_entry(entry_doc, key_pem: bytes | None = None, data_digest: str | None = None) -> dict:
    reasons = []
    out = {"schema": REPORT_SCHEMA, "result": "FAIL", "reasons": reasons,
           "proof_log_index": None, "proof_tree_size": None, "checkpoint_tree_size": None,
           "signature": None, "data_digest_bound": False}
    entry = _entry_from(entry_doc)
    if entry is None:
        reasons.append("entry_unreadable")
        return out
    try:
        body = base64.b64decode(entry["body"], validate=True)
        proof = entry["verification"]["inclusionProof"]
        path = [bytes.fromhex(h) for h in proof["hashes"]]
        idx, size = proof["logIndex"], proof["treeSize"]
        out["proof_log_index"], out["proof_tree_size"] = idx, size
        root = fold(leaf_hash(body), idx, size, path).hex()
        if root != str(proof["rootHash"]).lower():
            reasons.append("inclusion_path_does_not_fold_to_proof_root")
        checkpoint = proof.get("checkpoint", "")
        if not checkpoint:
            reasons.append("checkpoint_missing")
        else:
            origin, cp_size, cp_root = checkpoint_root(checkpoint)
            out["checkpoint_tree_size"] = cp_size
            if cp_root != str(proof["rootHash"]).lower():
                reasons.append("checkpoint_root_differs_from_proof_root")
            if key_pem is None:
                reasons.append("rekor_log_key_not_supplied")
            else:
                ok, why = _checkpoint_signature(checkpoint, key_pem)
                out["signature"] = "PASS" if ok is True else "INCONCLUSIVE" if ok is None else "FAIL"
                if ok is not True:
                    reasons.append(why)
        if data_digest is not None:
            try:
                payload = json.loads(body.decode("utf-8"))
                value = payload["spec"]["data"]["hash"]["value"]
                alg = payload["spec"]["data"]["hash"].get("algorithm", "sha256")
            except Exception:  # noqa: BLE001
                reasons.append("entry_body_has_no_hashedrekord_digest")
            else:
                if alg != "sha256" or str(value).lower() != data_digest.lower():
                    reasons.append("entry_body_digest_differs_from_anchored_file")
                else:
                    out["data_digest_bound"] = True
    except (KeyError, TypeError, ValueError, binascii.Error) as exc:
        reasons.append("entry_malformed:%s" % type(exc).__name__)
    hard = [r for r in reasons if r not in ("rekor_log_key_not_supplied", "cryptography_not_installed")]
    if hard:
        out["result"] = "FAIL"
    elif reasons:
        out["result"] = "INCONCLUSIVE"
    else:
        out["result"] = "PASS"
    return out
