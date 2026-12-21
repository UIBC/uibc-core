"""witness_registry.py (v0.8 draft) - k-of-n witness policy.

A policy is a named list of witnesses (id + Ed25519 public key) plus a quorum.
Validation: every cosignature must come from a *listed* key, ids must be
distinct, no witness may be the package seal key, and at least `quorum`
distinct witnesses must cosign.
"""
from . import signing, witness


def load_policy(doc: dict) -> dict:
    if not isinstance(doc, dict) or doc.get("schema") != "uibc-witness-policy/0.1":
        raise ValueError("unexpected policy schema")
    witnesses = doc.get("witnesses")
    if not isinstance(witnesses, list) or not witnesses:
        raise ValueError("witnesses must be a non-empty list")
    ids, keys = [], []
    for i, w in enumerate(witnesses):
        if not isinstance(w, dict):
            raise ValueError("witness[%d] is not an object" % i)
        wid = w.get("id")
        if not isinstance(wid, str) or not wid.strip():
            raise ValueError("witness[%d] id is empty" % i)
        pk = w.get("public_key")
        try:
            raw = signing.b64decode_strict(pk) if isinstance(pk, str) else b""
        except Exception as exc:  # noqa: BLE001
            raise ValueError("witness[%d] public_key is not strict base64: %s" % (i, exc)) from exc
        if not isinstance(raw, (bytes, bytearray)) or len(raw) != 32:
            raise ValueError("witness[%d] public_key is not a 32-byte Ed25519 key" % i)
        ids.append(wid)
        keys.append(pk)
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate witness id in policy")
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate witness public_key in policy")
    if not 0 < doc.get("quorum", 0) <= len(doc["witnesses"]):
        raise ValueError("quorum out of range")
    return doc


def verify_quorum(policy: dict, cosignatures: list, checkpoint_head: str,
                  seal_public_key_b64: str) -> tuple[bool, dict]:
    listed = {w["public_key"]: w["id"] for w in policy["witnesses"]}
    seen, good, rejected = set(), [], []
    for cos in cosignatures:
        pk = cos.get("public_key")
        if pk not in listed:
            rejected.append({"id": cos.get("witness_id"), "reason": "key not in policy"})
            continue
        if listed[pk] in seen:
            rejected.append({"id": listed[pk], "reason": "duplicate witness"})
            continue
        if pk == seal_public_key_b64:
            rejected.append({"id": listed[pk], "reason": "witness is the seal key"})
            continue
        if not witness.verify_cosignature(cos, checkpoint_head, seal_public_key_b64):
            rejected.append({"id": listed[pk], "reason": "cosignature invalid"})
            continue
        seen.add(listed[pk]); good.append(listed[pk])
    ok = len(good) >= policy["quorum"]
    return ok, {"quorum": policy["quorum"], "valid": good, "rejected": rejected,
                "satisfied": ok}
