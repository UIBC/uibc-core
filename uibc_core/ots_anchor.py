"""Optional OpenTimestamps proof verification for an external anchor.

Uses the optional ``opentimestamps`` package (never a hard runtime dependency).
A proof can be stronger than an RFC 3161 token, but only when it reaches a
Bitcoin block header and that header is checked: pending calendar attestations
stay INCONCLUSIVE, and block attestations without a caller-supplied block JSON
are also INCONCLUSIVE.  The block JSON is an input, not a trust authority; this
module verifies the proof's Merkle commitment against it, not Bitcoin PoW.
"""

from __future__ import annotations

import hashlib
import json

REPORT_SCHEMA = "uibc-ots-anchor-report/1"

__all__ = ["HAVE_OTS", "REPORT_SCHEMA", "verify_ots"]

try:
    from opentimestamps.core.serialize import BytesDeserializationContext  # noqa: F401
    HAVE_OTS = True
except Exception:  # noqa: BLE001
    HAVE_OTS = False


def _fail(reasons):
    return {"schema": REPORT_SCHEMA, "result": "FAIL", "reasons": reasons,
            "file_digest": None, "block_attestations": [], "pending_attestations": 0,
            "checked_blocks": 0, "blocks_supplied": 0}


def verify_ots(data: bytes, proof: bytes, block_json=None) -> dict:
    """Verify a detached OpenTimestamps proof over ``data``.

    ``block_json`` is one block object or a list of objects with ``height`` and
    ``merkle_root`` (Blockstream-style).  Without it, Bitcoin attestations are
    reported but cannot lift the result above INCONCLUSIVE.
    """
    if not HAVE_OTS:
        return {"schema": REPORT_SCHEMA, "result": "INCONCLUSIVE",
                "reasons": ["opentimestamps_not_installed"], "file_digest": None,
                "block_attestations": [], "pending_attestations": 0,
                "checked_blocks": 0, "blocks_supplied": 0}
    from opentimestamps.core.timestamp import DetachedTimestampFile

    try:
        detached = DetachedTimestampFile.deserialize(BytesDeserializationContext(proof))
    except Exception as exc:  # noqa: BLE001
        return _fail(["proof_unreadable:%s" % type(exc).__name__])
    digest = hashlib.sha256(data).digest()
    file_digest = getattr(detached, "file_digest", b"")
    if file_digest != digest:
        out = _fail(["digest_mismatch"])
        out["file_digest"] = file_digest.hex() if isinstance(file_digest, (bytes, bytearray)) else None
        return out

    bitcoin, pending = [], 0

    def walk(ts):
        nonlocal pending
        for att in ts.attestations:
            height = getattr(att, "height", None)
            if isinstance(height, int):
                bitcoin.append((height, bytes(ts.msg)))
            elif type(att).__name__ == "PendingAttestation":
                pending += 1
        for child in ts.ops.values():
            walk(child)

    try:
        walk(detached.timestamp)
    except Exception as exc:  # noqa: BLE001
        return _fail(["proof_walk_failed:%s" % type(exc).__name__])

    rows = [{"height": h, "merkle_root": m[::-1].hex()} for h, m in sorted(bitcoin)]
    out = {"schema": REPORT_SCHEMA, "file_digest": digest.hex(),
           "block_attestations": rows, "pending_attestations": pending,
           "checked_blocks": 0, "blocks_supplied": 0}
    if not bitcoin:
        out.update(result="INCONCLUSIVE",
                   reasons=["not_anchored" if pending else "no_block_or_pending_attestation"])
        return out

    blocks = {}
    if block_json is not None:
        try:
            if isinstance(block_json, (bytes, bytearray)):
                block_json = json.loads(block_json.decode("utf-8"))
            elif isinstance(block_json, str):
                block_json = json.loads(block_json)
            for block in (block_json if isinstance(block_json, list) else [block_json]):
                if isinstance(block, dict) and block.get("height") is not None:
                    blocks[int(block["height"])] = block
        except Exception:  # noqa: BLE001
            blocks = {}
    out["blocks_supplied"] = len(blocks)
    bad, unknown = [], []
    for row in rows:
        block = blocks.get(row["height"])
        if block is None:
            unknown.append(row["height"])
            continue
        stated = str(block.get("merkle_root", "")).lower()
        if stated != row["merkle_root"]:
            bad.append(row["height"])
            row["stated_merkle_root"] = stated
        else:
            row["header_match"] = True
            out["checked_blocks"] += 1
    if bad:
        out.update(result="FAIL", reasons=["block_header_mismatch:%s" % ",".join(map(str, bad))])
    elif unknown or out["checked_blocks"] != len(rows):
        out.update(result="INCONCLUSIVE",
                   reasons=["block_header_unverified:%s" % ",".join(map(str, unknown))])
    else:
        out.update(result="PASS", reasons=[])
    return out
