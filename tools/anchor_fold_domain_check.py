#!/usr/bin/env python3
"""Chris's rule, measured on the fold it was about.

His sentence, paraphrased: a proof that one case catches proves the fold is
reachable, not that it tests the fault the proof names. So the fold gets three
named situations, and each one gets a hostile anchor that must be refused for
its own reason, not merely refused.

    situation                                  expected first problem
    proof missing                              proof is missing or empty
    proof present, but for another subject      leaf_hash does not match the evidence leaf at that index
    proof present, wrong shape                  proof contains a non-hex sibling

A plain "resolved is False" would not be enough: that is the reachability claim
he objected to. The reasons are distinct on purpose - if two situations collapse
into one problem string, the fold has one branch doing two jobs and the check
exits non-zero.

Prints one deterministic line per situation, no timings, no paths. Exit 0 only if
the honest anchor resolves and every situation in CAUGHT is refused with its own
reason. The count in the verdict line is read from CAUGHT, not written out: until
0.5.12 it said "all three" while printing four, which is the same class of defect as
the rest of this file.
"""
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))

from uibc_core import anchor, merkle

LEAVES = [("leaf-%02d" % i).encode() for i in range(4)]
HASHES = [merkle.leaf_hash(b) for b in LEAVES]
ROOT = merkle.root_hash(HASHES)


def honest(i=1):
    return {
        "id": "honest-%d" % i,
        "version": 1,
        "leaf_hash": HASHES[i].hex(),
        "index": i,
        "size": len(HASHES),
        "root": ROOT.hex(),
        "proof": list(merkle.build_proof(HASHES, i)),
        "anchored_at": "2026-12-24T00:00:00Z",
    }


def for_another_subject():
    """A proof that is perfectly valid - for leaf 2 - carried by an anchor claiming leaf 1."""
    # The anchor sits at index 1 with index 1's proof, but names leaf 2 as its subject.
    a = honest(1)
    a["id"], a["leaf_hash"] = "wrong-subject", HASHES[2].hex()
    return a


def proof_for_another_index():
    """The complement: the anchor names the right subject but carries the wrong proof."""
    a = honest(2)
    a["id"], a["leaf_hash"], a["index"] = "wrong-proof", HASHES[1].hex(), 1
    return a


def wrong_shape():
    a = honest(1)
    a["id"] = "wrong-shape"
    a["proof"] = ["zz" * 32] + a["proof"][1:]
    return a


def revise_missing():
    a = honest(1)
    a["id"] = "missing-proof"
    a["proof"] = []
    return a


def main():
    ok = True
    resolved, problems = anchor.resolve(honest(1), root=ROOT, leaves=HASHES)
    print("positive honest anchor: resolved=%s problems=%d" % (resolved, len(problems)))
    ok = ok and resolved and not problems

    checks = [
        ("proof missing", revise_missing(), "proof is missing or empty"),
        ("proof present but for another subject", for_another_subject(),
         "leaf_hash does not match the evidence leaf at that index"),
        ("proof present but the proof belongs to another index", proof_for_another_index(),
         "inclusion proof does not verify against the declared root"),
        ("proof present but wrong shape", wrong_shape(), "proof contains a non-hex sibling"),
    ]
    for name, doc, expected in checks:
        got_resolved, got = anchor.resolve(doc, root=ROOT, leaves=HASHES)
        hit = (not got_resolved) and bool(got) and got[0] == expected
        print("caught[%s]: %s%s" % (name, got[0] if got else "NOTHING", "" if hit else "  <-- WRONG REASON"))
        ok = ok and hit

    print("VERDICT: %s" % (("all %d situations caught with their own reason" % len(checks)) if ok else "ONE OR MORE SITUATIONS NOT CAUGHT"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
