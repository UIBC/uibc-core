# -*- coding: utf-8 -*-
"""Emit the additive edge-path file for the five-leaf Merkle tree.

Why this is a separate file and not an edit of docs/conformance/vectors.json:
that file's sha256 (51494762…) is pinned in docs/OUTSIDER-FILES.txt,
docs/outsider-rerun-receipt.json and manifest.json. Rewriting it would make an
outsider's existing receipt stop matching, which is the one thing a receipt must
never do. So the two missing edge paths ship beside it, under the same root, and
say plainly what they add.

Konrad Gruszka's point (2026-12-24): of the 29 vectors, only l03/l04/l05 carried
a path, all three the index-2 path, so a reader had our bytes for the middle and
nothing for either edge. index 0 and index 4 are exactly the two edges.

Output: docs/conformance/vectors-edges-20261224.json
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "conformance" / "vectors-edges-20261224.json"

sys.path.insert(0, str(ROOT))
from uibc_core import merkle as _merkle  # noqa: E402

ITEMS = [b"evidence-1", b"evidence-2", b"evidence-3", b"evidence-4", b"evidence-5"]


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
            out.append("right")
            n = k
        else:
            out.append("left")
            i -= k
            n -= k
    return out


def main():
    leaves = [_merkle.leaf_hash(i) for i in ITEMS]
    root = _merkle.root_hash(leaves).hex()
    vectors = []
    for idx, vid, why in (
        (0, "l06-inclusion-index-0",
         "the leftmost leaf: three siblings, all on the right; the third is the same "
         "promoted tail that l03 uses, so the two paths share a node"),
        (4, "l07-inclusion-index-4",
         "the promoted odd tail: ONE sibling and it sits on the LEFT while the index is "
         "even, so a verifier that derives left/right from index parity refuses a valid proof"),
    ):
        proof = _merkle.audit_path(leaves, idx)
        vectors.append({
            "id": vid,
            "kind": "merkle_inclusion",
            "leaves_utf8": [i.decode() for i in ITEMS],
            "leaf_utf8": ITEMS[idx].decode(),
            "index": idx,
            "size": len(ITEMS),
            "proof_hex": [h.hex() for h in proof],
            "proof_sides": sides_from_split(len(ITEMS), idx),
            "expected_root_hex": root,
            "expected_verdict": "included",
            "check": "recompute the root from this leaf, its index, the tree size and the sibling "
                     "path; it must equal expected_root_hex and the verdict must be included. " + why,
        })
    doc = {
        "schema": "uibc-core/conformance-vectors-edges@1",
        "generated_by": "tools/conformance_vectors_edges.py",
        "adds_to": "docs/conformance/vectors.json (uibc-core/conformance-vectors@3, sha256 "
                   "51494762e09da63ef552649055128568c8c299c656bcffc2a64a0bd15666d043)",
        "why_a_separate_file": "the pinned file's hash appears in docs/OUTSIDER-FILES.txt, "
                               "docs/outsider-rerun-receipt.json and manifest.json; editing it would "
                               "invalidate an outsider receipt. These two vectors are additive and "
                               "share the same root.",
        "root_hex": root,
        "erratum_l05": "l05's check text in the pinned file says the index decides left/right at "
                       "every step. That holds only while every subtree is full. l07 is the "
                       "counterexample: index 4 of 5 is even and its sibling is on the left, "
                       "because the split, not the parity, fixes the side.",
        "vectors": vectors,
    }
    OUT.write_bytes(json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8") + b"\n")
    b = OUT.read_bytes()
    # A hash is only worth quoting if the bytes are the same on every platform.
    # Python text mode on Windows turns \n into \r\n, so a file written there and
    # a file cloned with LF would have two different hashes for one "same" file.
    # This gate refuses the CRLF variant instead of letting the difference out.
    if b"\r" in b:
        print("RED: %s contains CR bytes; write it as LF so one hash means one file" % OUT.name)
        return 1
    print("wrote %s  %d bytes  sha256=%s" % (OUT, len(b), hashlib.sha256(b).hexdigest()))
    for v in vectors:
        print("  %-24s idx=%d sides=%s" % (v["id"], v["index"], "".join(s[0] for s in v["proof_sides"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
