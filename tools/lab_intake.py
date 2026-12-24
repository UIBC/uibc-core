#!/usr/bin/env python3
"""Turn an incoming letter into a lab case, run what the case declares, and put the
result on the wall.

Why this exists
---------------
A correspondent writes "your fold tests the wrong fault". That is a case, not an
email. The case has to survive: who raised it, against which bytes, which of our
layers it lands on, which artefact is supposed to answer it, what command a reader
can run, and what happened when we ran it. Without those six things, next week's
reply is a different conversation with the same words.

Design rules (the ones that make this evidence instead of paperwork)
-------------------------------------------------------------------
1. A case may be `answered` only if it carries an executed command, its stdout and
   its exit code. Otherwise it is `open` or `held`, and the report says so.
2. `held` must name what is missing. "Not yet" is not a reason; "the mutant is not
   written" is.
3. Every case carries the correspondent's message id, so the report can be traced
   back to the letter that produced it and nobody has to trust the summary.
4. The bundle is digested with `lab_manifest.py` and checked with
   `check_lab_bundle.py`; a report that cannot produce its bundle is not a report.
5. Deterministic under `SOURCE_DATE_EPOCH`: same cases + same epoch -> same bytes.

Usage
-----
    python tools/lab_intake.py add --case lab/cases/EXAMPLE.json
    python tools/lab_intake.py run   --out run/20261224 --epoch 1794700800
    python tools/lab_intake.py report --run run/20261224 --out lab/REPORT.md
    python tools/lab_intake.py selftest
"""
import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
__version__ = "uibc-lab-intake-v0"
CASES = os.path.join(REPO, "lab", "cases")
LAYERS = ("registry", "evidence", "gates")
STATUSES = ("answered", "open", "held")
REQUIRED = ("id", "raised_by", "message_id", "arrived", "question", "layer",
            "artefact", "status")


def _sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def load_case(path):
    with open(path, encoding="utf-8") as fh:
        case = json.load(fh)
    problems = []
    for key in REQUIRED:
        if not case.get(key):
            problems.append("missing %s" % key)
    if case.get("layer") not in LAYERS:
        problems.append("layer must be one of %s, got %r" % (", ".join(LAYERS), case.get("layer")))
    if case.get("status") not in STATUSES:
        problems.append("status must be one of %s, got %r" % (", ".join(STATUSES), case.get("status")))
    if case.get("status") == "held" and not case.get("held_because"):
        problems.append("status=held requires held_because (say what is missing)")
    if case.get("status") == "answered" and not case.get("command"):
        problems.append("status=answered requires command: an answer without a run is an opinion")
    # A case may declare the situations it claims to cover and list the ones it has
    # actually caught. A catch set smaller than the declared set is Chris's objection
    # turned into arithmetic: declared three, caught one, and the case is not answered
    # however green the run was. Undeclared coverage is allowed and is counted as
    # undeclared rather than treated as complete.
    domain = case.get("domain")
    caught = case.get("caught")
    if domain is not None or caught is not None:
        if not isinstance(domain, list) or not isinstance(caught, list):
            problems.append("domain and caught must both be lists when either is present")
        else:
            extra = [c for c in caught if c not in domain]
            if extra:
                problems.append("caught names situations outside the declared domain: %s" % ", ".join(extra))
            if case.get("status") == "answered" and set(caught) != set(domain):
                problems.append(
                    "status=answered but coverage is incomplete: declared %d, caught %d (%s)"
                    % (len(domain), len(caught), ", ".join(sorted(set(domain) - set(caught))) or "-"))
    if problems:
        raise SystemExit("%s: %s" % (os.path.basename(path), "; ".join(problems)))
    return case


def collect(root=CASES):
    cases = []
    for name in sorted(os.listdir(root)):
        if name.endswith(".json"):
            cases.append(load_case(os.path.join(root, name)))
    return cases


def run_case(case, outdir, epoch):
    """Execute the case's command, keep stdout/stderr/exit, digest the three."""
    entry = {"id": case["id"], "status": case["status"], "ran": False}
    if case["status"] != "answered":
        entry["note"] = "not executed: status=%s%s" % (
            case["status"], (" (%s)" % case["held_because"]) if case.get("held_because") else "")
        return entry
    cwd = os.path.join(REPO, case.get("cwd", "."))
    env = dict(os.environ)
    if epoch:
        env["SOURCE_DATE_EPOCH"] = str(epoch)
    cmd = case["command"]
    argv = cmd if isinstance(cmd, list) else shlex.split(cmd)
    stem = os.path.join(outdir, case["id"])
    p = subprocess.run(argv, cwd=cwd, env=env, capture_output=True)
    files = {}
    for suffix, blob in (("out", p.stdout), ("err", p.stderr)):
        path = "%s.%s" % (stem, suffix)
        with open(path, "wb") as fh:
            fh.write(blob)
        files[suffix] = {"path": os.path.relpath(path, outdir).replace("\\", "/"),
                         "bytes": len(blob), "sha256": _sha256_bytes(blob)}
    entry.update({
        "ran": True,
        "command": cmd if isinstance(cmd, str) else " ".join(argv),
        "cwd": case.get("cwd", "."),
        "exit": p.returncode,
        "files": files,
        "expect_exit": case.get("expect_exit"),
        "as_declared": (case.get("expect_exit") is None) or (p.returncode == case.get("expect_exit")),
    })
    return entry


def build(cases, outdir, epoch):
    os.makedirs(outdir, exist_ok=True)
    results = [run_case(c, outdir, epoch) for c in cases]
    doc = {
        "kind": "uibc-lab-intake-v0",
        "epoch": epoch,
        "cases_total": len(cases),
        "by_status": {s: sum(1 for c in cases if c["status"] == s) for s in STATUSES},
        "by_layer": {l: sum(1 for c in cases if c["layer"] == l) for l in LAYERS},
        "as_declared": sum(1 for r in results if r.get("as_declared")),
        "results": results,
    }
    path = os.path.join(outdir, "intake.json")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    return doc, path


def render(doc, cases, out):
    lines = []
    lines.append("# Lab intake report\n")
    lines.append("Cases: %d — answered %d, open %d, held %d. "
                 "Ran as declared: %d of %d.\n" % (
                     doc["cases_total"], doc["by_status"]["answered"],
                     doc["by_status"]["open"], doc["by_status"]["held"],
                     doc["as_declared"], doc["cases_total"]))
    lines.append("| id | layer | status | ran | exit | artefact | raised by |")
    lines.append("|---|---|---|---|---|---|---|")
    by_id = {c["id"]: c for c in cases}
    for r in doc["results"]:
        c = by_id[r["id"]]
        lines.append("| %s | %s | %s | %s | %s | `%s` | %s |" % (
            c["id"], c["layer"], c["status"],
            "yes" if r.get("ran") else "no",
            r.get("exit") if r.get("ran") else "—",
            c["artefact"], c["raised_by"]))
    lines.append("")
    for c in cases:
        r = next(x for x in doc["results"] if x["id"] == c["id"])
        lines.append("## %s — %s\n" % (c["id"], c["question"]))
        lines.append("- layer: %s" % c["layer"])
        lines.append("- raised by: %s, message `<%s>`, arrived %s" % (
            c["raised_by"], c["message_id"], c["arrived"]))
        lines.append("- artefact: `%s`" % c["artefact"])
        if c.get("command"):
            lines.append("- command: `%s`" % (c["command"] if isinstance(c["command"], str) else " ".join(c["command"])))
        lines.append("- status: %s%s" % (c["status"], (" — " + c["held_because"]) if c.get("held_because") else ""))
        if c.get("domain") is not None:
            lines.append("- coverage: declared %d (%s), caught %d (%s)" % (
                len(c["domain"]), ", ".join(c["domain"]),
                len(c.get("caught") or []),
                ", ".join(sorted(set(c["domain"]) - set(c.get("caught") or []))) or "all"))
        if r.get("ran"):
            lines.append("- measured: exit %s (%s), stdout sha256 `%s`" % (
                r["exit"], "as declared" if r["as_declared"] else "NOT as declared",
                r["files"]["out"]["sha256"][:16]))
        else:
            lines.append("- measured: %s" % r.get("note", "no run"))
        if c.get("resolution"):
            lines.append("- resolution: %s" % c["resolution"])
        lines.append("")
    text = "\n".join(lines) + "\n"
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return text


def selftest():
    """Same cases + same epoch -> identical bytes; a held case without a reason is refused."""
    import tempfile
    tmp = tempfile.mkdtemp(prefix="intake_selftest_")
    cases = collect()
    a, _ = build(cases, os.path.join(tmp, "a"), "1794700800")
    b, _ = build(cases, os.path.join(tmp, "b"), "1794700800")
    same = json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    print("determinism: %s" % ("PASS" if same else "FAIL"))
    bad = os.path.join(tmp, "bad.json")
    with open(bad, "w", encoding="utf-8") as fh:
        json.dump({"id": "x", "raised_by": "y", "message_id": "z", "arrived": "now",
                   "question": "q", "layer": "gates", "artefact": "a", "status": "held"}, fh)
    try:
        load_case(bad)
        print("held-without-reason: FAIL (accepted)")
        ok = False
    except SystemExit:
        print("held-without-reason: PASS (refused)")
        ok = True
    return 0 if (same and ok) else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add")
    p.add_argument("--case", required=True)
    p = sub.add_parser("run")
    p.add_argument("--out", required=True)
    p.add_argument("--epoch", default=None)
    p = sub.add_parser("report")
    p.add_argument("--run", required=True)
    p.add_argument("--out", required=True)
    sub.add_parser("selftest")
    a = ap.parse_args()

    if a.cmd == "add":
        case = load_case(a.case)
        print("case ok: %s (%s, %s)" % (case["id"], case["layer"], case["status"]))
        return 0
    if a.cmd == "run":
        cases = collect()
        doc, path = build(cases, a.out, a.epoch)
        # Exit is about the answered cases only: an open or held case is a named
        # gap, not a failure. Something that claimed an answer and then deviated
        # from what it declared is the failure, and it has to be loud.
        ran = [r for r in doc["results"] if r["ran"]]
        ok = all(r["as_declared"] for r in ran)
        print("cases %d | answered %d open %d held %d | ran %d, as declared %d | %s" % (
            doc["cases_total"], doc["by_status"]["answered"], doc["by_status"]["open"],
            doc["by_status"]["held"], len(ran), doc["as_declared"], path))
        return 0 if ok else 1
    if a.cmd == "report":
        with open(os.path.join(a.run, "intake.json"), encoding="utf-8") as fh:
            doc = json.load(fh)
        cases = collect()
        text = render(doc, cases, a.out)
        print("report %d bytes -> %s" % (len(text.encode("utf-8")), a.out))
        return 0
    return selftest()


if __name__ == "__main__":
    sys.exit(main())
