"""Resealing is a sequence, and a sequence nobody wrote down is a guess.

Every generated artefact in this repository hashes another one: the export
bundle covers the gate reports, the event log indexes them, the transparency
leaves hash the event log and the bundle, the evidence index lists the log, and
the tamper corpus describes the bundle. Round 64 hit four separate "stale"
readings on a tree nobody had edited, and every one of them was the same shape:
a producer ran before the thing it reads had been produced.

This module makes the sequence checkable instead of remembered. It does not
need a declared dependency graph, because the graph can be measured: hash the
tree, run one producer, hash again, and the files that moved are the ones that
producer writes. The property that matters is then a single sentence --

    running the whole sequence twice must leave the tree where the first run
    left it.

A producer that stamps the clock into its output every time it runs fails that
sentence, and that is what makes it worth checking: the second run is the
cheapest possible reader of "did anything I wrote depend on being run last".
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess

SCHEMA = "uibc-reseal-run/v1"
RECEIPT = "governance/reseal-run.json"

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}

# Files a suite run rewrites by design (a benchmark stamps its own clock). Naming
# them here is a claim that can be checked: if one of them ever stops moving, the
# entry is stale and this list is wrong, which is cheaper to notice than a silent
# convergence check that always passes.
VOLATILE = ("tools/out/mutation_benchmark.json",)


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def tree_digests(root):
    """Every file under `root`, by content, minus the caches and volatile ones."""
    out = {}
    volatile = set(VOLATILE)  # both sides are forward-slash, on any platform
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            full = os.path.join(base, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if rel in volatile:
                continue
            try:
                out[rel] = _sha(full)
            except OSError:
                out[rel] = "unreadable"
    return out


def moved(before, after):
    keys = set(before) | set(after)
    return sorted(k for k in keys if before.get(k) != after.get(k))


def run_step(root, argv, timeout=1800):
    r = subprocess.run(argv, cwd=root, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    tail = [ln for ln in (r.stdout or r.stderr or "").strip().splitlines() if ln.strip()]
    return r.returncode, (tail[-1][:200] if tail else "")


def run_pass(root, steps, log=print):
    """Run every step once, in the given order; report what each one wrote."""
    out = []
    before = tree_digests(root)
    for step in steps:
        rc, tail = run_step(root, step["run"])
        after = tree_digests(root)
        touched = moved(before, after)
        out.append({"name": step["name"], "rc": rc, "tail": tail, "wrote": touched})
        log("%-16s rc=%d  wrote %d file(s)  %s"
            % (step["name"], rc, len(touched), tail))
        before = after
        if rc != 0:
            break
    return out, before


def receipt_doc(pass_one, pass_two_drift, final, steps):
    artifacts = {}
    for step in steps:
        for rel in step.get("writes") or []:
            if rel in final:
                artifacts[rel] = final[rel]
    for run in pass_one:
        for rel in run["wrote"]:
            if rel in final:
                artifacts[rel] = final[rel]
    return {
        "schema": SCHEMA,
        "note": ("Running the ordered producers a second time must leave the tree where the "
                 "first run left it. A file in `drift` is a producer that depends on being "
                 "run last; a file in `artifacts` is one this sequence is responsible for."),
        "order": [s["name"] for s in steps],
        "converged": not pass_two_drift,
        "drift": pass_two_drift,
        "artifacts": artifacts,
    }


def write_receipt(root, doc):
    path = os.path.join(root, *RECEIPT.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=2, sort_keys=True)
        fh.write("\n")


def receipt_problems(root, doc):
    """Does the receipt still describe the bytes that are here?"""
    problems = []
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return ["receipt: schema is %r, expected %r"
                % ((doc or {}).get("schema") if isinstance(doc, dict) else doc, SCHEMA)]
    if not doc.get("order"):
        problems.append("receipt: no order recorded")
    if doc.get("converged") is not True:
        problems.append("receipt: the recorded run did not converge (drift: %s)"
                        % (", ".join(doc.get("drift") or []) or "unnamed"))
    arts = doc.get("artifacts") or {}
    if not arts:
        problems.append("receipt: no artifact named")
    for rel, want in sorted(arts.items()):
        full = os.path.join(root, *rel.split("/"))
        if not os.path.exists(full):
            problems.append("receipt names %s, which is not on the tree" % rel)
        elif _sha(full) != want:
            problems.append("receipt names %s as %s, the tree has %s"
                            % (rel, str(want)[:12], _sha(full)[:12]))
    return problems