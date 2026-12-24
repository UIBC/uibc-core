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
    """Sides bottom-up, matching the order the proof arrives in.

    The walk below descends from the root, so it builds the list top-down; the
    proof from audit_path() is leaf-first. Returning the top-down list here would
    compare siblings against the wrong levels — a defect that stays invisible on
    palindromic paths (all-right, or a single step) and shows up only on the
    promoted edges. It showed up on 6 of the 8 six- and seven-leaf vectors.
    """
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
    out.reverse()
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


def div_table(sizes=range(2, 9)) -> list[tuple[int, int]]:
    out = []
    for n in sizes:
        for i in range(n):
            s = sides_from_split(n, i)
            if len(s) != len(sides_from_parity(len(s), i)) or s != sides_from_parity(len(s), i):
                out.append((n, i))
    return out


def check_table(vectors_path: pathlib.Path) -> int:
    """The declared divergence table must equal the one computed from the rule.

    A claim pair that is merely written down rots; this recomputes all pairs for
    sizes 2..8 and refuses a file whose table disagrees with the rule it cites.
    """
    doc = json.loads(vectors_path.read_text(encoding="utf-8"))
    declared = doc.get("divergence_table")
    if declared is None:
        print("%s: no divergence_table to check" % vectors_path.name)
        return 0
    got = {(r["size"], r["index"]) for r in declared}
    want = set(div_table())
    if got == want:
        print("table ok: %d rows, sizes 2..8" % len(want))
        return 0
    print("TABLE MISMATCH")
    for x in sorted(want - got):
        print("  missing %s" % (x,))
    for x in sorted(got - want):
        print("  extra   %s" % (x,))
    return 1


def default_paths() -> list[pathlib.Path]:
    out = [DEFAULT_VECTORS]
    for name in ("vectors-edges-20261224.json", "vectors-promoted-20261224.json"):
        f = DEFAULT_VECTORS.with_name(name)
        if f.exists():
            out.append(f)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vectors", action="append", default=None,
                    help="repeatable; defaults to vectors.json plus the additive edges file")
    ap.add_argument("--parity", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--table-check", action="store_true",
                    help="recompute the submitted/parity divergence table for sizes 2..8")
    a = ap.parse_args()
    paths = [pathlib.Path(p) for p in a.vectors] if a.vectors else default_paths()
    if a.table_check:
        return max([check_table(p) for p in paths] + [0])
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

