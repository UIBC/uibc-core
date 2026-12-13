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

Convergence alone still cannot say *which* bytes a step stands behind: a step
that writes nothing because its output is already there, and a step that writes
nothing because it is broken, look identical. So there is a second sentence --

    take a step's declared outputs away, run that step alone, and the tree must
    come back byte for byte, with nothing else moving.

That one is a wipe, not a diff: a producer that quietly reads its own previous
output out of the tree cannot pass it, because the previous output is in a
temporary directory while the step runs. It also turns "these are my files" from
a comment into a claim that fails when it is wrong -- a step that writes a file
it did not declare leaves that file changed, and a step that fails to recreate a
declared file is named immediately.

One step is deliberately not wiped: the transparency log is append-only, and
wiping it would destroy the history it exists to keep. Its reason is recorded in
the receipt rather than left as a silent exception.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile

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
    doc = {
        "schema": SCHEMA,
        "note": ("Running the ordered producers a second time must leave the tree where the "
                 "first run left it. A file in `drift` is a producer that depends on being "
                 "run last; a file in `artifacts` is one this sequence is responsible for. "
                 "`proved` names the steps whose declared outputs were taken away and rebuilt "
                 "byte for byte; `not_proved` says why a step was not wiped."),
        "order": [s["name"] for s in steps],
        "converged": not pass_two_drift,
        "drift": pass_two_drift,
        "declared": {s["name"]: list(s.get("writes") or []) for s in steps},
        "proved": [],
        "not_proved": {},
        "artifacts": artifacts,
    }
    return doc


POINTER = os.path.join(tempfile.gettempdir(), "uibc-reseal-stash.json")


def _stash_manifest(root, stash):
    return os.path.join(stash, "manifest.json"), {"root": os.path.abspath(root),
                                                 "stash": stash}


def recover_orphaned_stash(root=None, log=print):
    """A wiped step that was killed leaves files in a temp directory.

    The honest failure of a wipe is that killing it mid-step hands the next
    reader a tree with a hole in it. The pointers below make that recoverable:
    every stash writes a manifest before it takes anything away, and the next run
    puts back whatever is missing before it starts. Returns the files restored.
    """
    if not os.path.exists(POINTER):
        return []
    try:
        with open(POINTER, encoding="utf-8") as fh:
            info = json.load(fh)
    except (OSError, ValueError):
        os.remove(POINTER)
        return []
    stash = info.get("stash") or ""
    oroot = info.get("root") or ""
    if root is not None and os.path.abspath(root) != oroot:
        return []          # another checkout's mess, not ours to touch
    restored = []
    if os.path.isdir(stash):
        for name in sorted(os.listdir(stash)):
            if name == "manifest.json":
                continue
            rel = name.replace("__", "/")
            dest = os.path.join(oroot, *rel.split("/"))
            if not os.path.exists(dest):
                os.makedirs(os.path.dirname(dest) or oroot, exist_ok=True)
                shutil.move(os.path.join(stash, name), dest)
                restored.append(rel)
        shutil.rmtree(stash, ignore_errors=True)
    try:
        os.remove(POINTER)
    except OSError:
        pass
    if restored:
        log("RESEAL RECOVERED: put back %d file(s) a killed wipe had taken away: %s"
            % (len(restored), ", ".join(restored[:6])))
    return restored


def prove_step(root, step, timeout=1800):
    """Take a step's declared outputs away, run it alone, see the tree come back.

    Returns a dict with `restored` (declared files that came back with the same
    bytes), `wrong` (declared files that came back different), `missing` (declared
    files the step did not recreate), and `collateral` (files the step changed
    that it never declared). Anything in the last three is a defect, not a note.
    """
    decl = [r.replace(os.sep, "/") for r in (step.get("writes") or [])]
    before = tree_digests(root)
    stash = tempfile.mkdtemp(prefix="uibc-reseal-")
    stashed = {}
    mpath, info = _stash_manifest(root, stash)
    with open(mpath, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(info, fh)
    with open(POINTER, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(info, fh)
    try:
        for rel in decl:
            full = os.path.join(root, *rel.split("/"))
            if os.path.exists(full):
                dest = os.path.join(stash, rel.replace("/", "__"))
                shutil.move(full, dest)
                stashed[rel] = dest
        rc, tail = run_step(root, step["run"], timeout=timeout)
        after = tree_digests(root)
        restored, wrong, missing = [], [], []
        for rel in decl:
            if rel not in after:
                missing.append(rel)
            elif after[rel] == before.get(rel):
                restored.append(rel)
            else:
                wrong.append(rel)
        collateral = [r for r in moved(before, after) if r not in decl]
        # Leave the tree as it was found: a step that could not recreate a file
        # gets its old bytes back, so the next reader is not handed a hole.
        for rel in missing:
            if rel in stashed:
                dest = os.path.join(root, *rel.split("/"))
                os.makedirs(os.path.dirname(dest) or root, exist_ok=True)
                shutil.move(stashed[rel], dest)
                stashed.pop(rel, None)
    finally:
        shutil.rmtree(stash, ignore_errors=True)
        try:
            os.remove(POINTER)
        except OSError:
            pass
    return {"name": step["name"], "rc": rc, "tail": tail, "declared": decl,
            "restored": restored, "wrong": wrong, "missing": missing,
            "collateral": collateral}


def prove_steps(root, steps, log=print):
    proved, refused = [], {}
    for step in steps:
        reason = step.get("no_wipe")
        if reason:
            refused[step["name"]] = reason
            log("%-16s skipped: %s" % (step["name"], reason))
            continue
        res = prove_step(root, step)
        ok = (res["rc"] == 0 and not res["wrong"] and not res["missing"]
              and not res["collateral"])
        log("%-16s rc=%d  rebuilt %d  %s"
            % (step["name"], res["rc"], len(res["restored"]),
               "OK" if ok else "DEFECT"))
        if ok:
            proved.append(step["name"])
        else:
            for rel in res["missing"]:
                log("  MISSING %s: the step did not recreate it" % rel)
            for rel in res["wrong"]:
                log("  WRONG   %s: came back with different bytes" % rel)
            for rel in res["collateral"]:
                log("  EXTRA   %s: changed but not declared" % rel)
            if res["rc"] != 0:
                log("  FAILED  rc=%d %s" % (res["rc"], res["tail"]))
    return proved, refused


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
    if not isinstance(doc.get("declared"), dict):
        problems.append("receipt: no `declared` map -- the receipt does not say which files "
                        "each step stands behind, so it cannot say the order was followed")
    else:
        for name in doc.get("order") or []:
            if name not in doc["declared"]:
                problems.append("receipt: step %s is in the order but declares nothing" % name)
        proved = doc.get("proved") or []
        refused = doc.get("not_proved") or {}
        for name in doc.get("order") or []:
            if name not in proved and name not in refused:
                problems.append("receipt: step %s was neither rebuilt byte for byte nor "
                                "excused with a reason" % name)
        for name, reason in sorted(refused.items()):
            if not str(reason).strip():
                problems.append("receipt: step %s is excused without a reason" % name)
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