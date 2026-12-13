"""Reseal every generated artefact in the order the artefacts themselves demand.

    python tools/reseal.py --run      # run the sequence, then prove it converges
    python tools/reseal.py --check    # does the receipt still describe this tree?

The order below is the one round 64 had to work out by hand, after four separate
"stale" readings on a tree nobody had edited. It is not declared as a graph: the
graph is measured (`uibc_core/reseal.py` hashes the tree around each producer),
and the property claimed is the one that can be falsified cheaply -- running the
sequence twice leaves the tree where the first run left it.
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from uibc_core import reseal as R  # noqa: E402

PY = sys.executable
MAX_PASSES = 3

# Producers before consumers, every time. The reason is in each comment, because
# the comment is the only thing a reader has to check against reality.
STEPS = [
    # Producers before consumers, every time. Each step names what it is
    # responsible for: a sequence that changes nothing in a steady tree must
    # still be able to say which bytes it is standing behind.
    {"name": "econ", "run": [PY, "tools/econ_gate.py"],
     "writes": ["governance/econ-report.json", "docs/ECOSYSTEM.md"]},
    {"name": "access", "run": [PY, "tools/access_gate.py"],
     "writes": ["governance/access-report.json", "docs/ACCESSIBILITY.md",
                "docs/I18N-DRIFT.md"]},
    {"name": "moat", "run": [PY, "tools/moat_report.py", "--write"],
     "writes": ["docs/MOATS-AND-STAGES.md"]},
    # The monitor reads the reports above, so it runs after them.
    {"name": "observability", "run": [PY, "tools/observability_gate.py"],
     "writes": ["governance/event-log.json", "governance/observability-report.json",
                "docs/OBSERVABILITY.md"]},
    # The tamper corpus is packed into the export bundle, so it comes before it.
    {"name": "tamper", "run": [PY, "tools/bundle_tamper_check.py", "--write"],
     "writes": ["docs/bundle-tamper.json", "docs/BUNDLE-TAMPER.md"]},
    # The bundle packs everything above; the portability page names its digest.
    {"name": "portability", "run": [PY, "tools/portability_gate.py"],
     "writes": ["governance/export-bundle.json", "governance/portability-report.json",
                "docs/PORTABILITY.md"]},
    # The log hashes the event log and the bundle, so it runs after both. It is
    # the one artefact whose value *is* its history: wiping it to prove it can be
    # rebuilt would delete the record the rebuild is supposed to attest to. Its
    # reproducibility is therefore only the convergence one, and it says so.
    {"name": "transparency", "run": [PY, "tools/transparency_gate.py", "--build",
                                     "--rewrite",
                                     "reseal: the ordered run rewrote evidence the log covers"],
     "writes": ["governance/transparency-log.json", "governance/transparency-report.json"],
     "no_wipe": "append-only: wiping the log would delete the history it exists to keep, "
                "so it is checked by convergence only"},
    # The index lists the log's root, so it comes after the log.
    {"name": "index", "run": [PY, "tools/build_evidence_index.py", "--write"],
     "writes": ["docs/EVIDENCE-INDEX.md"]},
]

# The outsider receipt is deliberately absent: sealing it needs a commit first
# (the inventory it digests is a tracked file), so it cannot be a step in a run
# that produces the very bytes that commit would contain. Its own tool says so.


def main(argv):
    if "--run" in argv:
        log = print
        # A wipe that was killed mid-step leaves the tree with a hole in it. Put
        # those bytes back before measuring anything, or the first thing the run
        # would measure is the damage.
        R.recover_orphaned_stash(HERE, log=log)
        before = R.tree_digests(HERE)
        passes, history = 0, []
        # A merged tree can need more than two passes: the first pass repairs what
        # the merge left behind, and only then does a steady pass mean anything. The
        # number is bounded and recorded, because "run it until it stops moving" with
        # no bound is a way to never fail.
        while passes < MAX_PASSES:
            passes += 1
            runs, after = R.run_pass(HERE, STEPS, log=log if passes == 1 else (lambda *_: None))
            failed = [r for r in runs if r["rc"] != 0]
            if failed:
                doc = R.receipt_doc(runs, [], after, STEPS)
                doc["converged"] = False
                doc["passes"] = passes
                R.write_receipt(HERE, doc)
                print("RESEAL FAIL: %s returned %d (%s)"
                      % (failed[0]["name"], failed[0]["rc"], failed[0]["tail"]))
                return 1
            history = runs
            moved = R.moved(before, after)
            before = after
            if not moved:
                break
        doc = R.receipt_doc(history, [] if not moved else moved, before, STEPS)
        doc["passes"] = passes
        if moved:
            doc["converged"] = False
            doc["proved"], doc["not_proved"] = [], {}
            R.write_receipt(HERE, doc)
            print("RESEAL DID NOT CONVERGE after %d passes: %d file(s) still move on every "
                  "run -- a producer that depends on being run last" % (passes, len(moved)))
            for rel in moved[:8]:
                print("  DRIFT %s" % rel)
            return 1
        # Convergence says the sequence is stable. It does not say that each step
        # can still stand behind its own bytes; that needs the wipe.
        proved, refused = R.prove_steps(HERE, STEPS)
        doc["proved"], doc["not_proved"] = proved, refused
        R.write_receipt(HERE, doc)
        bad = [s["name"] for s in STEPS
               if s["name"] not in proved and s["name"] not in refused]
        if bad:
            print("RESEAL FAIL: %d step(s) could not rebuild their own declared outputs: %s"
                  % (len(bad), ", ".join(bad)))
            print("A step that cannot rebuild its output from its inputs is a step whose "
                  "bytes nobody can rederive, which makes the receipt an assertion.")
            return 1
        print("RESEAL CONVERGED: %d step(s), %d pass(es), %d artefact(s) named in %s"
              % (len(STEPS), passes, len(doc["artifacts"]), R.RECEIPT))
        print("RESEAL PROVED: %d step(s) rebuilt byte for byte from their inputs, %d excused "
              "with a reason" % (len(proved), len(refused)))
        return 0

    if "--check" in argv:
        path = os.path.join(HERE, *R.RECEIPT.split("/"))
        if not os.path.exists(path):
            print("RESEAL FAIL: no receipt at %s -- run `python tools/reseal.py --run`"
                  % R.RECEIPT)
            return 1
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        problems = R.receipt_problems(HERE, doc)
        for p in problems:
            print("FAIL %s" % p)
        if problems:
            print("RESEAL FAIL: %d problem(s)" % len(problems))
            return 1
        print("RESEAL OK: %d step(s) in the recorded order, %d artefact(s) still the ones "
              "the run produced, %d rebuilt from their inputs, %d excused"
              % (len(doc.get("order") or []), len(doc.get("artifacts") or {}),
                 len(doc.get("proved") or []), len(doc.get("not_proved") or {})))
        return 0

    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))