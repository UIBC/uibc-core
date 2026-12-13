"""Record and check where every conformance case came from.

    python tools/case_origin.py --write   # (re)record digests, keeping origins
    python tools/case_origin.py --check   # read the ledger against the tree

``--write`` never invents a machine. A case already in the ledger keeps the
machine it was recorded on; a case written before the rule says
``unknown-before-rule`` and stays that way; only a case first seen now gets the
host it is being written on.
"""

import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (HERE,):
    if p not in sys.path:
        sys.path.insert(0, p)

from uibc_core import case_origin as co  # noqa: E402

LEDGER = os.path.join(HERE, co.LEDGER)


def load():
    if not os.path.isfile(LEDGER):
        return {"schema": co.SCHEMA, "cases": {}}
    with open(LEDGER, encoding="utf-8") as fh:
        return json.load(fh)


def write():
    old = load()
    old_cases = old.get("cases") or {}
    today = datetime.date.today().isoformat()
    rows = {}
    for name in co.case_names(HERE):
        digest, _ = co.manifest(HERE, name)
        prev = old_cases.get(name) or {}
        stamped = co.bump(prev, digest, today)
        rows[name] = {
            "kind": prev.get("kind") or "authored",
            "machine": prev.get("machine") or co.UNKNOWN_MACHINE,
            "recorded": stamped["recorded"],
            "revisions": stamped["revisions"],
            "digest": digest,
        }
        for key in ("generator", "generator_sha256", "note"):
            if prev.get(key):
                rows[name][key] = prev[key]
    doc = {
        "_note": ("Where each conformance case came from. The digest is recomputed "
                  "every run, so a case that changes after the fact stops matching. "
                  "Cases that predate the rule carry %r rather than a hostname: the "
                  "machine is not knowable now, and guessing it would be worse than "
                  "saying so." % co.UNKNOWN_MACHINE),
        "schema": co.SCHEMA,
        "cases": rows,
    }
    with open(LEDGER, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return doc


def main(argv):
    if "--write" in argv:
        doc = write()
        print("written: %s (%d case(s))" % (os.path.relpath(LEDGER, HERE),
                                            len(doc["cases"])))
    ledger = load()
    reading = co.read(HERE, ledger)
    problems = co.origin_problems(HERE, ledger)
    print("cases: {cases}  rows: {rows}  digest verified: {digest_verified}  "
          "machine unknown-before-rule: {unknown_before_rule}  generated: {generated}  "
          "rewritten since first recorded: {revised}"
          .format(**reading))
    if problems:
        for p in problems:
            print("FAIL %s" % p)
        print("CASE ORIGINS FAIL: %d problem(s)" % len(problems))
        return 1
    print("CASE ORIGINS OK: every case on the tree has a row, and every row still "
          "describes the bytes it was written for")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))