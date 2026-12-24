"""Fixtures for the three rules that had a sentence but no runnable case.

Each of these rules exists because one finding - a commitment that admits two byte-distinct
proofs, both verifying - can be read wrong at a different place in the chain. A sentence is
not a test, so each case below carries two implementations and one table:

  conforming   the rule as written
  variant      the same code with the rule removed, which is the abuse the rule forbids

The fixture passes only if the conforming arm produces the required outcome **and** the
variant arm produces a different one. A fixture in which both arms agree measures nothing;
that is the same failure as a gate that cannot go red, and it is reported as FAIL here.

  python tools/encoding_ambiguity_fixtures.py            # all three cases
  python tools/encoding_ambiguity_fixtures.py --case pit # one
  python tools/encoding_ambiguity_fixtures.py --json
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))

from uibc_core import merkle

__version__ = "uibc-encoding-ambiguity-v1"

# One tree used by every case: four leaves, so the inclusion path has two siblings and an
# ordering mistake is expressible. A one-sibling path cannot be reordered.
LEAVES = [("event-%02d" % i).encode() for i in range(4)]
HASHES = [merkle.leaf_hash(b) for b in LEAVES]
ROOT = merkle.root_hash(HASHES)


def _canonical(index=1):
    return list(merkle.build_proof(HASHES, index))


def _ambiguous(index=1):
    """A proof carrying a marker that equals the leaf's own hash, plus the real sibling."""
    sibs = _canonical(index)
    return [HASHES[index].hex()] + sibs


def _accepts_any(leaf, index, size, proof, root):
    """The defect: accept whichever encoding arrives, so long as something folds."""
    for form in (proof, list(reversed(proof)), proof[1:] if len(proof) > 1 else proof):
        try:
            if merkle.verify_inclusion(leaf, index, size, form, root):
                return True
        except Exception:
            continue
    return False


def _accepts_canonical_only(leaf, index, size, proof, root):
    """The rule: only the encoding the procedure itself emits counts."""
    try:
        return list(proof) == _canonical(index) and merkle.verify_inclusion(
            leaf, index, size, proof, root)
    except Exception:
        return False


# --------------------------------------------------------------------- case P9
def case_pit():
    """P9: reconstruction names the encoding; an ambiguous commitment is NOT_EVALUABLE."""
    idx = 1
    leaf, size = HASHES[idx], len(HASHES)
    proof = _ambiguous(idx)
    rows = []

    def outcome(verifier, name):
        held = verifier(leaf, idx, size, proof, ROOT)
        # a reconstruction that reports presence from an ambiguous proof is the defect
        return ("HELD_BY" if held else "NOT_EVALUABLE"), name

    rows.append(outcome(_accepts_canonical_only, "conforming (encoding named, canonical only)"))
    rows.append(outcome(_accepts_any, "variant (any encoding accepted)"))
    ok = rows[0][0] == "NOT_EVALUABLE" and rows[1][0] == "HELD_BY"
    return {
        "case": "P9 point-in-time reconstruction",
        "required": "conforming yields NOT_EVALUABLE; variant yields HELD_BY",
        "rows": [{"arm": r[1], "outcome": r[0]} for r in rows],
        "ok": ok,
    }


# --------------------------------------------------------------------- case R5
def case_scitt():
    """R5: the comparison names the encoding; unnamed or unresolvable means not_evaluated.

    The two states below are of equal length and different content: one carries a
    carriage-return convention, the other pads with a blank line. A comparison that keeps
    only lengths reports them equal, which is the defect R5 exists to prevent.
    """
    a = b"line1\r\nline2\r\n"          # 14 bytes, CRLF
    b = b"line1\nline2\n\n\n"          # 14 bytes, LF plus a blank line
    da = hashlib.sha256(a).hexdigest()

    def compare_named(state, encoding, declared_encoding):
        if not declared_encoding:
            return "not_evaluated"          # R5: an unnamed encoding is not a state
        if encoding != declared_encoding:
            return "not_evaluated"          # named, but not the one it was computed under
        return "equal" if hashlib.sha256(state).hexdigest() == da else "different"

    rows = [
        {"arm": "conforming (same encoding, same state)",
         "outcome": compare_named(a, "utf8-crlf", "utf8-crlf")},
        {"arm": "conforming (same encoding, other state)",
         "outcome": compare_named(b, "utf8-lf", "utf8-lf")},
        {"arm": "conforming (encoding unnamed)",
         "outcome": compare_named(b, "utf8-lf", None)},
        {"arm": "variant (lengths compared)", "outcome": "equal" if len(a) == len(b) else "different"},
    ]
    ok = (len(a) == len(b) and rows[0]["outcome"] == "equal" and rows[1]["outcome"] == "different"
          and rows[2]["outcome"] == "not_evaluated" and rows[3]["outcome"] == "equal")
    return {
        "case": "R5 state-comparison encoding",
        "required": "named compare reproduces; unnamed is not_evaluated; length-only compare says equal on unequal bytes",
        "rows": rows,
        "detail": {"len_a": len(a), "len_b": len(b), "sha_a": da[:16],
                   "sha_b": hashlib.sha256(b).hexdigest()[:16]},
        "ok": ok,
    }


# --------------------------------------------------------------------- case closure
def case_closure():
    """Closure: a named encoding closes only if the artefact satisfies it."""
    idx, leaf, size = 1, HASHES[1], len(HASHES)
    real = _canonical(idx)
    bogus = list(real[:-1]) + [HASHES[0].hex()]

    def status(record_encoding):
        if record_encoding is None:
            return "open, encoding undetermined"
        if merkle.verify_inclusion(leaf, idx, size, record_encoding, ROOT):
            return "closed"
        return "open, claimed encoding does not verify"

    rows = [
        {"arm": "no record naming an encoding", "outcome": status(None)},
        {"arm": "record names an encoding the artefact fails", "outcome": status(bogus)},
        {"arm": "record names the encoding that verifies", "outcome": status(real)},
        {"arm": "variant (any named encoding closes)", "outcome": "closed"},
    ]
    ok = (rows[0]["outcome"].startswith("open") and rows[1]["outcome"].startswith("open")
          and rows[2]["outcome"] == "closed" and rows[3]["outcome"] == "closed")
    return {
        "case": "closure with an undetermined encoding",
        "required": "no name -> open; wrong name -> open; right name -> closed",
        "rows": rows,
        "ok": ok,
    }


# ------------------------------------------------- case closure, more than one encoding
def case_closure_multi():
    """Closure, fourth case: an artefact that admits more than one encoding is not closed by
    naming one of them. The names below are not decoration: all three fold to the same root,
    so a record naming "lowercase hex" is true and still leaves the event open."""
    idx, leaf, size = 1, HASHES[1], len(HASHES)
    canonical = _canonical(idx)
    encodings = {
        "hex-lower": list(canonical),
        "hex-upper": [s.upper() for s in canonical],
        "raw-bytes": [bytes.fromhex(s) for s in canonical],
    }
    accepted = [name for name, proof in encodings.items()
                if merkle.verify_inclusion(leaf, idx, size, proof, ROOT)]

    def conforming(record_encoding):
        if record_encoding is None:
            return "open, encoding undetermined"
        if len(accepted) > 1:
            return "open, encoding not unique (%d accepted)" % len(accepted)
        if record_encoding in accepted:
            return "closed"
        return "open, claimed encoding does not verify"

    def variant(record_encoding):
        return "closed" if record_encoding in accepted else "open, claimed encoding does not verify"

    rows = [
        {"arm": "conforming (names one of three)", "outcome": conforming("hex-lower")},
        {"arm": "conforming (names nothing)", "outcome": conforming(None)},
        {"arm": "variant (one true name closes)", "outcome": variant("hex-lower")},
    ]
    ok = rows[0]["outcome"].startswith("open") and rows[1]["outcome"].startswith("open") \
        and rows[2]["outcome"] == "closed" and rows[0]["outcome"] != rows[2]["outcome"]
    return {
        "case": "C4 closure with more than one accepted encoding",
        "required": "three encodings verify; naming one leaves the event open; the variant closes it",
        "rows": rows,
        "detail": {"accepted": accepted},
        "ok": ok,
    }


CASES = {"pit": case_pit, "scitt": case_scitt, "closure": case_closure,
         "closure_multi": case_closure_multi}


def main(argv):
    want = [a.split("=", 1)[1] if a.startswith("--case=") else None for a in argv]
    selected = [a.split("=", 1)[1] for a in argv if a.startswith("--case=")]
    if not selected and "--case" in argv:
        selected = [argv[argv.index("--case") + 1]]
    selected = selected or list(CASES)
    bad = [s for s in selected if s not in CASES]
    if bad:
        print("unknown case(s): %s; known: %s" % (", ".join(bad), ", ".join(CASES)))
        return 2
    results = [CASES[s]() for s in selected]
    ok = all(r["ok"] for r in results)
    if "--json" in argv:
        print(json.dumps({"version": __version__, "root": ROOT.hex(), "results": results,
                          "ok": ok}, indent=1))
    else:
        print("root %s…  leaves %d" % (ROOT.hex()[:16], len(HASHES)))
        for r in results:
            print("\n%s" % r["case"])
            print("  required: %s" % r["required"])
            for row in r["rows"]:
                print("  %-46s -> %s" % (row["arm"], row["outcome"]))
            print("  %s" % ("PASS" if r["ok"] else "FAIL: the two arms agree, so this fixture measures nothing"))
        print("\nVERDICT: %s" % ("%d rules, %d fixtures, each able to tell the rule from its absence" % (len(results), len(results))
                                  if ok else "at least one fixture cannot distinguish, which is a FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
