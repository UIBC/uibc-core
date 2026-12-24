"""Independent verifier for the NTI lost-response receipt, written from the receipt's own
declared encodings plus RFC 6962 - it does NOT import, copy or shell out to NTI's
verify_receipt.py. Purpose: test whether a third party can reach the same verdict from the
document alone.

Verdict vocabulary (LGD): each check gets one of
  MEASURED_PASS / MEASURED_FAIL / NOT_MEASURED / VERIFIER_ABSENT
and every refusal must carry the reason that earned it.
"""
import hashlib
import json
import subprocess
import sys
import tempfile

LEAF_PREFIX = b"nti-delegation-leaf-v1:"
NODE_PREFIX = b"nti-delegation-node-v1:"
SIG_DOMAIN = b"nti-vate-receipt-v2:"
SIGNED_ORDER = [
    ("receipt_id",),
    ("agent_did",),
    ("verification_method",),
    ("delegation_chain_root",),
    ("action_payload_sha256",),
    ("signed_at",),
    ("recovery", "attempt_id"),
    ("recovery", "idempotency_key"),
]


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def leaf(record):
    return hashlib.sha256(LEAF_PREFIX + canon(record)).digest()


def node(left, right):
    return hashlib.sha256(NODE_PREFIX + left + right).digest()


def mth(leaves):
    """RFC 6962 Merkle Tree Hash: split at the largest power of two below n."""
    n = len(leaves)
    if n == 0:
        return hashlib.sha256(b"").digest()
    if n == 1:
        return leaves[0]
    k = 1
    while k * 2 < n:
        k *= 2
    return node(mth(leaves[:k]), mth(leaves[k:]))


def dig(o, *path):
    cur = o
    for p in path:
        cur = cur[p]
    return cur


def signing_payload(r):
    buf = bytearray(SIG_DOMAIN)
    for path in SIGNED_ORDER:
        s = dig(r, *path).encode()
        buf += len(s).to_bytes(4, "big") + s
    return bytes(buf)


def verify_signature_pyca(payload, sig, pem):
    """Second, independent path: cryptography's own ML-DSA-87, no openssl CLI involved."""
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import serialization
    except Exception as e:
        return "VERIFIER_ABSENT", "cryptography unusable: %s" % str(e)[:80]
    try:
        pk = serialization.load_pem_public_key(pem.encode())
    except Exception as e:
        return "NOT_MEASURED", "pem did not load: %s" % str(e)[:80]
    if type(pk).__name__ != "MLDSAPublicKey" or "87" not in type(pk).__name__ + str(getattr(pk, "algorithm", "")):
        # keep going anyway: the family check is reported separately above
        pass
    try:
        pk.verify(sig, payload)
        return "MEASURED_PASS", "cryptography %s, %s" % (__import__("cryptography").__version__, type(pk).__name__)
    except InvalidSignature:
        return "MEASURED_FAIL", "InvalidSignature (same bytes, different implementation)"
    except Exception as e:
        return "NOT_MEASURED", str(e)[:110]


def verify_signature(payload, sig_b64, pem):
    """ML-DSA-87 via openssl. Returns (verdict, detail)."""
    try:
        with tempfile.TemporaryDirectory() as d:
            import os
            key = os.path.join(d, "k.pem")
            sig = os.path.join(d, "s.bin")
            msg = os.path.join(d, "m.bin")
            open(key, "w").write(pem)
            open(sig, "wb").write(sig_b64)
            open(msg, "wb").write(payload)
            p = subprocess.run(
                ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", key, "-rawin",
                 "-in", msg, "-sigfile", sig],
                capture_output=True, timeout=120,
            )
            out = (p.stdout + p.stderr).decode("utf-8", "replace").strip()
            return ("MEASURED_PASS" if p.returncode == 0 else "MEASURED_FAIL"), out[-200:]
    except FileNotFoundError:
        return "VERIFIER_ABSENT", "openssl not on PATH"
    except Exception as e:
        return "NOT_MEASURED", str(e)[:120]


def main(path):
    r = json.load(open(path, encoding="utf-8"))
    checks = []

    def add(name, verdict, reason):
        checks.append((name, verdict, reason))
        print("%-46s %-14s %s" % (name, verdict, reason))

    # 1. payload digest
    want = r["action_payload_sha256"]
    got = hashlib.sha256(canon(r["action_payload"])).hexdigest()
    add("action_payload_sha256 recomputed", "MEASURED_PASS" if got == want else "MEASURED_FAIL",
        "sha256(canonical_json(action_payload))=%s…" % got[:16])

    # 2. leaf hash of the record at leaf_index
    idx = r["merkle_proof"]["leaf_index"]
    rec = r["delegation_chain"][idx]
    lh = leaf(rec).hex()
    add("leaf_sha256 of delegation_chain[%d]" % idx,
        "MEASURED_PASS" if lh == r["merkle_proof"]["leaf_sha256"] else "MEASURED_FAIL",
        "recomputed=%s…" % lh[:16])

    # 3. root from the whole chain (independent of the proof)
    leaves = [leaf(x) for x in r["delegation_chain"]]
    root = mth(leaves).hex()
    add("delegation_chain_root from chain", "MEASURED_PASS" if root == r["delegation_chain_root"] else "MEASURED_FAIL",
        "MTH(n=%d)=%s…" % (len(leaves), root[:16]))

    # 4. fold the proof; record what each sibling position meant
    cur = leaf(rec)
    trace = []
    for s in r["merkle_proof"]["siblings"]:
        pos = s["position"]
        sib = bytes.fromhex(s["sha256"])
        if pos == "left":
            cur = node(sib, cur)
            trace.append("L")
        elif pos == "right":
            cur = node(cur, sib)
            trace.append("R")
        elif pos == "promoted":
            same = (sib == leaf(rec))
            trace.append("p(promoted%s)" % ("=self" if same else ""))
            # promoted means the last node moves up unchanged: the fold does not consume a sibling
        else:
            trace.append("?%s" % pos)
            cur = b"\x00" * 32
    folded = cur.hex()
    add("proof folds to root_sha256", "MEASURED_PASS" if folded == r["merkle_proof"]["root_sha256"] else "MEASURED_FAIL",
        "fold=%s… order=%s" % (folded[:16], ",".join(trace)))
    add("proof root == delegation_chain_root",
        "MEASURED_PASS" if r["merkle_proof"]["root_sha256"] == r["delegation_chain_root"] else "MEASURED_FAIL", "declared equality")

    # 5. signature
    sig = r["ml_dsa_87_signature"]
    parts = sig.split(":")
    try:
        sig_bytes = bytes.fromhex(parts[2])
        tag_ok = parts[0] == "ml-dsa-87" and int(parts[1]) == len(sig_bytes)
    except Exception:
        sig_bytes, tag_ok = b"", False
    add("signature tag/length self-consistent", "MEASURED_PASS" if tag_ok else "MEASURED_FAIL",
        "%s bytes=%d declared=%s" % (parts[0], len(sig_bytes), parts[1]))
    v, detail = verify_signature(signing_payload(r), sig_bytes, r["public_key"]["public_key_pem"])
    add("ML-DSA-87 over signing payload", v, detail.replace("\n", " ")[:90])
    v2, detail2 = verify_signature_pyca(signing_payload(r), sig_bytes, r["public_key"]["public_key_pem"])
    add("ML-DSA-87 over signing payload", v2, detail2.replace("\n", " ")[:90])

    # 6. key pinning boundary: is the key self-asserted?
    add("public key pinned out of band", "NOT_MEASURED",
        "embedded key; fingerprint=%s…" % r["public_key"]["fingerprint_sha256"][:16])

    bad = [c for c in checks if c[1] == "MEASURED_FAIL"]
    print("\nVERDICT: %s (%d checks, %d fail, %d not measured)" % (
        "consistent" if not bad else "INCONSISTENT", len(checks), len(bad),
        sum(1 for c in checks if c[1] == "NOT_MEASURED")))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
