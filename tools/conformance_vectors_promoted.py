# -*- coding: utf-8 -*-
"""Emit inclusion vectors for the promoted edge at larger sizes, plus the table
that says where split-derived and parity-derived sides disagree.

l07 showed one case (index 4 of 5). One case is an anecdote. This file makes it
a table: for every tree size 2..8 and every index, whether the RFC 6962 split
and the index-parity shortcut pick the same sides. Then it ships the paths for
the divergent indices of the two sizes above five, so a reader can test their
verifier on more than the one edge we happened to find first.

Output: docs/conformance/vectors-promoted-20261224.json (LF only).
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "conformance" / "vectors-promoted-20261224.json"
SIZES = (6, 7)
TABLE_SIZES = range(2, 9)

sys.path.insert(0, str(ROOT))
from uibc_core import merkle as _merkle  # noqa: E402


def k_of(n):
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def sides_from_split(size, index):
    out, n, i = [], size, index
    while n > 1:
        k = k_of(n)
        if i < k:
            out.append("R")
            n = k
        else:
            out.append("L")
            i -= k
            n -= k
    # The walk descends from the root; audit_path() returns leaf-first siblings.
    out.reverse()
    return "".join(out)


def sides_from_parity(steps, index):
    out, i = [], index
    for _ in range(steps):
        out.append("R" if i % 2 == 0 else "L")
        i //= 2
    return "".join(out)


def divergence_table():
    rows = []
    for n in TABLE_SIZES:
        for i in range(n):
            s = sides_from_split(n, i)
            p = sides_from_parity(len(s), i)
            if s != p:
                rows.append({"size": n, "index": i, "split_sides": s, "parity_sides": p})
    return rows


def main():
    table = divergence_table()
    vectors = []
    for n in SIZES:
        items = [("evidence-%d" % (j + 1)).encode() for j in range(n)]
        leaves = [_merkle.leaf_hash(x) for x in items]
        root = _merkle.root_hash(leaves).hex()
        for i in range(n):
            s = sides_from_split(n, i)
            if s == sides_from_parity(len(s), i):
                continue
            proof = _merkle.audit_path(leaves, i)
            vectors.append({
                "id": "p-%d-%d" % (n, i),
                "kind": "merkle_inclusion",
                "leaves_utf8": [x.decode() for x in items],
                "leaf_utf8": items[i].decode(),
                "index": i,
                "size": n,
                "proof_hex": [h.hex() for h in proof],
                "proof_sides": list(s),
                "expected_root_hex": root,
                "expected_verdict": "included",
                "check": "same rule as the five-leaf tree: recompute the root from this leaf, its "
                         "index, the size and the path; it must equal expected_root_hex. The "
                         "sibling sides here are the ones the split gives (%s) and they differ "
                         "from what index parity would give (%s), so this vector refuses a "
                         "parity-based verifier." % (s, sides_from_parity(len(s), i)),
            })
    doc = {
        "schema": "uibc-core/conformance-vectors-promoted@1",
        "generated_by": "tools/conformance_vectors_promoted.py",
        "adds_to": "docs/conformance/vectors.json (pinned) and "
                   "docs/conformance/vectors-edges-20261224.json (five-leaf edges)",
        "why": "l07 is one case; a table is an argument. Sizes 6 and 7 put the promoted edge at "
               "another parity and, inside size 6, inside a full subtree too, so the divergence is "
               "not a single-index quirk.",
        "divergence_table": table,
        "vectors": vectors,
    }
    OUT.write_bytes(json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    b = OUT.read_bytes()
    if b"\r" in b:
        print("RED: %s contains CR bytes; write it as LF so one hash means one file" % OUT.name)
        return 1
    print("wrote %s  %d bytes  sha256=%s" % (OUT.name, len(b), hashlib.sha256(b).hexdigest()))
    print("divergence rows: %d  |  vectors: %d (%s)"
          % (len(table), len(vectors), ", ".join(v["id"] for v in vectors)))
    by_size = {}
    for r in table:
        by_size.setdefault(r["size"], []).append(r["index"])
    for n in sorted(by_size):
        print("  size=%d diverging indices: %s" % (n, by_size[n]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

