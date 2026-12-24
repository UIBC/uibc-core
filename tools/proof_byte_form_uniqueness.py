"""merkle-proof-byte-form-uniqueness: a root admits exactly one proof byte form.

Origin (2026-12-24): an external receipt fixture carried two siblings for a three-leaf
tree - one of them a "promoted" entry whose value equalled the leaf's own hash. Reading
the promoted entry as non-participating (RFC 6962) folded to the declared root; folding it
as an ordinary sibling gave a different root; reversing the sibling order still verified.
One root, at least two byte-distinct proofs, and no sentence saying which reading is right.

This tool states the missing rule and makes it fail:

  R9  A root admits exactly one proof byte form. A verifier that accepts a second form is
      non-conformant, and every refusal must name the structural difference that earned it.

Every refusal below carries its own reason - a generic "invalid proof" is the defect this
file exists to prevent.

  python tools/proof_byte_form_uniqueness.py            # human table, exit 0 iff rule holds
  python tools/proof_byte_form_uniqueness.py --json     # machine
"""
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))

from uibc_core import merkle

__version__ = "uibc-proof-byte-form-v0"

# Four leaves, so the canonical path has two siblings: with one sibling there is no
# ordering to get wrong, and the interesting case cannot be expressed.
LEAVES = [("leaf-%02d" % i).encode() for i in range(4)]
HASHES = [merkle.leaf_hash(b) for b in LEAVES]
ROOT = merkle.root_hash(HASHES)
INDEX = 1
CANON = list(merkle.build_proof(HASHES, INDEX))


def verifies(proof):
    """Ask the library's own verifier - the rule has to hold for what everyone would run."""
    try:
        return bool(merkle.verify_inclusion(HASHES[INDEX], INDEX, len(HASHES), list(proof), ROOT))
    except Exception:
        return False


def structural_reason(sibs):
    """Why this byte form is not the canonical one, in terms of the bytes themselves.

    The point of naming the difference this precisely: two refusals that share one sentence
    are indistinguishable in a log, and a log you cannot tell apart is a log that cannot be
    audited.  So "extra sibling" is not enough - it has to say which value, and what that
    value is a copy of.
    """
    if len(sibs) != len(CANON):
        added = _multiset_minus(sibs, CANON)
        removed = _multiset_minus(CANON, sibs)
        if added and not removed:
            bits = []
            for h in added:
                if h == HASHES[INDEX].hex():
                    bits.append("the leaf's own hash")
                elif h in CANON:
                    bits.append("a copy of canonical sibling %d" % CANON.index(h))
                else:
                    bits.append("an unrelated hash %s…" % h[:12])
            where = "prepended" if sibs[-len(CANON):] == CANON else ("appended" if sibs[:len(CANON)] == CANON else "inserted")
            return "%d siblings, canonical %d; the extra entry is %s, %s" % (
                len(sibs), len(CANON), " and ".join(bits), where)
        if removed and not added:
            return "%d siblings, canonical %d; sibling %s… is missing" % (
                len(sibs), len(CANON), removed[0][:12])
    if sorted(sibs) == sorted(CANON):
        return "same siblings in a different order (%s)" % " vs ".join(
            "%d:%s…" % (i, h[:8]) for i, h in enumerate(sibs))
    pos = next((i for i, (a, b) in enumerate(zip(sibs, CANON)) if a != b), 0)
    return "sibling content differs at position %d" % pos


def _multiset_minus(a, b):
    """Elements of a not accounted for by b, counting duplicates."""
    tmp = list(a)
    for x in b:
        if x in tmp:
            tmp.remove(x)
    return tmp


def variants():
    out = [("canonical", list(CANON))]
    out.append(("self hash prepended as a sibling", [HASHES[INDEX].hex()] + CANON))
    out.append(("sibling order reversed", list(reversed(CANON))))
    out.append(("last sibling duplicated", CANON + [CANON[-1]]))
    out.append(("one sibling dropped", CANON[:1]))
    return out


def run():
    rows, ok = [], True
    for name, sibs in variants():
        same = json.dumps(sibs) == json.dumps(CANON)
        v = verifies(sibs)
        if name == "canonical":
            verdict = "ACCEPT" if v else "REJECT"
            reason = "verifies against the declared root" if v else "canonical form does not verify"
            ok = ok and v
        elif same:
            verdict, reason = "REJECT", "byte-identical to the canonical form"
        elif v:
            # the dangerous case: a second byte form that verifies
            verdict = "REJECT"
            reason = "verifies, but is not the canonical byte form (%s)" % structural_reason(sibs)
            ok = False
        else:
            verdict, reason = "REJECT", "does not verify (%s)" % structural_reason(sibs)
        rows.append({"form": name, "siblings": len(sibs), "verifies": v,
                     "verdict": verdict, "reason": reason})
    accepts = [r for r in rows if r["verdict"] == "ACCEPT"]
    reasons = [r["reason"] for r in rows if r["verdict"] == "REJECT"]
    ok = ok and len(accepts) == 1 and len(set(reasons)) == len(reasons)
    return rows, ok, len(set(reasons)), len(reasons)


def main(argv):
    rows, ok, distinct, total = run()
    payload = {"version": __version__, "root": ROOT.hex(), "index": INDEX, "size": len(HASHES),
               "rows": rows, "distinct_reasons": distinct, "rejections": total, "ok": ok}
    if "--json" in argv:
        print(json.dumps(payload, indent=1))
    else:
        print("root %s…  index %d  size %d  canonical siblings %d" % (ROOT.hex()[:16], INDEX, len(HASHES), len(CANON)))
        print("%-38s %-5s %-6s %-9s %s" % ("byte form", "sibs", "verify", "verdict", "reason"))
        for r in rows:
            print("%-38s %-5d %-6s %-9s %s" % (r["form"], r["siblings"], r["verifies"], r["verdict"], r["reason"]))
        print("\naccepted forms: %d | rejections with distinct reasons: %d/%d" % (
            sum(1 for r in rows if r["verdict"] == "ACCEPT"), distinct, total))
        print("VERDICT: %s" % ("exactly one byte form is accepted; every other form is refused with the difference that earned it" if ok
                               else "RULE BROKEN: a second form was accepted, or two refusals shared one reason"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
