# -*- coding: utf-8 -*-
"""Check every Merkle inclusion vector in docs/conformance/vectors.json.

Two modes, on purpose:

  (default)  sides come from the RFC 6962 split — the rule as written;
  --parity   sides come from index parity — the rule as it is often implemented.

The second is not a bug report about us, it is a control: on the promoted odd
tail (l07, index 4 of 5) the sibling is on the left while the index is even, so
a parity-based verifier refuses a valid proof. If --parity ever passes every
vector, this file's premise is wrong and the tool says so out loud.

Usage:
  python tools/check_inclusion_vectors.py [--vectors PATH] [--parity] [--self-test]
Exit: 0 all vectors behave as expected, 1 otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

DEFAULT_VECTORS = pathlib.Path(__file__).resolve().parent.parent / "docs" / "conformance" / "vectors.json"


def sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def leaf_hash(b: bytes) -> bytes:
    return sha256(b"\x00" + b)


def node_hash(l: bytes, r: bytes) -> bytes:
    return sha256(b"\x01" + l + r)


def k_of(n: int) -> int:
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def sides_from_split(size: int, index: int) -> list[str]:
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


def sides_from_parity(n_steps: int, index: int) -> list[str]:
    out, i = [], index
    for _ in range(n_steps):
        out.append("right" if i % 2 == 0 else "left")
        i //= 2
    return out


def recompute(leaf: bytes, proof: list[bytes], sides: list[str]) -> bytes:
    cur = leaf_hash(leaf)
    for h, side in zip(proof, sides):
        cur = node_hash(cur, h) if side == "right" else node_hash(h, cur)
    return cur


def check(vectors_path: pathlib.Path, parity: bool) -> tuple[int, list[str]]:
    doc = json.loads(vectors_path.read_text(encoding="utf-8"))
    rows, bad, n = [], [], 0
    for v in doc.get("vectors", []):
        if v.get("kind") != "merkle_inclusion":
            continue
        n += 1
        leaf = v["leaf_utf8"].encode()
        proof = [bytes.fromhex(h) for h in v["proof_hex"]]
        want = v["expected_verdict"]
        if parity:
            sides = sides_from_parity(len(proof), v["index"])
        else:
            sides = sides_from_split(v["size"], v["index"])
            if len(sides) != len(proof):
                bad.append("%s: split shape gives %d steps but the proof has %d"
                           % (v["id"], len(sides), len(proof)))
                continue
        got_root = recompute(leaf, proof, sides).hex()
        included = got_root == v["expected_root_hex"]
        verdict = "included" if included else "not_included"
        mark = "ok " if verdict == want else "MISMATCH"
        if verdict != want:
            bad.append("%s: expected %s, got %s (root %s…)"
                       % (v["id"], want, verdict, got_root[:12]))
        rows.append("%-28s idx=%d steps=%d verdict=%-12s %s" %
                    (v["id"], v["index"], len(proof), verdict, mark))
    for r in rows:
        print(r)
    print("\n%d inclusion vectors, %d mismatched" % (n, len(bad)))
    return (0 if not bad else 1), bad


def self_test(paths: list[pathlib.Path]) -> int:
    """Run both modes over the union of the given files.

    Only the union can prove the point: the parity control needs l07 to be
    present, and the pinned file alone does not carry it.
    """
    rc_split, bad_split = check_many(paths, parity=False)
    print("\n-- parity control (expected to fail on the promoted tail) --")
    rc_par, bad_par = check_many(paths, parity=True)
    fails = [b.split(":")[0] for b in bad_par]
    print("\nparity mode rejected: %s" % (", ".join(fails) or "nothing"))
    ok = (rc_split == 0) and ("l07-inclusion-index-4" in fails)
    print("\nSELFTEST %s — rule-as-written passes all; parity fails l07" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def check_many(paths: list[pathlib.Path], parity: bool) -> tuple[int, list[str]]:
    rc, bad = 0, []
    for p in paths:
        r, b = check(p, parity=parity)
        rc = max(rc, r)
        bad += b
    return rc, bad


def default_paths() -> list[pathlib.Path]:
    out = [DEFAULT_VECTORS]
    edge = DEFAULT_VECTORS.with_name("vectors-edges-20261224.json")
    if edge.exists():
        out.append(edge)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vectors", action="append", default=None,
                    help="repeatable; defaults to vectors.json plus the additive edges file")
    ap.add_argument("--parity", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    paths = [pathlib.Path(p) for p in a.vectors] if a.vectors else default_paths()
    if a.self_test:
        return self_test(paths)
    rcs, allbad = [], []
    for p in paths:
        print("== %s" % p.name)
        rc, bad = check(p, parity=a.parity)
        rcs.append(rc)
        allbad += bad
        print()
    for b in allbad:
        print("BAD:", b)
    return max(rcs)


if __name__ == "__main__":
    sys.exit(main())
