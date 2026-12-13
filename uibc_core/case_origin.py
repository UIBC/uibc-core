# -*- coding: utf-8 -*-
"""Where each conformance case came from, and whether it is still that case.

A9 asked a question this repository could not answer: "the test environment is
contaminated - can the audit name every asset's origin?" It could not, because
nothing recorded an origin, and the reading stayed UNKNOWN for months. UNKNOWN is
honest but it is also cheap: it costs nothing and it never changes.

What can be decided offline is smaller and worth more: for every case directory,
a digest over its bytes, the kind of thing it is (authored, generated, imported),
and the machine that produced it. A case that changes after the fact no longer
matches its digest, so "the corpus drifted under us" stops being a suspicion and
becomes a failing check.

What still cannot be decided is said in the reading rather than hidden: the 58
cases that predate this rule have no recorded machine. Their rows say
``unknown-before-rule`` instead of inventing a hostname, and the count of those is
printed every run.
"""
import datetime
import hashlib
import os

CASE_ROOT = os.path.join("conformance", "cases")
LEDGER = os.path.join("governance", "case-origins.json")
SCHEMA = "uibc-case-origins/v1"
KINDS = ("authored", "generated", "imported")
UNKNOWN_MACHINE = "unknown-before-rule"


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def case_names(root):
    base = os.path.join(root, CASE_ROOT)
    if not os.path.isdir(base):
        return []
    return sorted(n for n in os.listdir(base) if os.path.isdir(os.path.join(base, n)))


def manifest(root, name):
    """One digest over every file in a case directory, path-sorted."""
    base = os.path.join(root, CASE_ROOT, name)
    rows = []
    for dirpath, dirnames, names in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for fname in sorted(names):
            if fname.endswith((".pyc", ".pyo")):
                continue
            full = os.path.join(dirpath, fname)
            rel = os.path.relpath(full, base).replace(os.sep, "/")
            rows.append((rel, _sha256_file(full)))
    rows.sort()
    h = hashlib.sha256()
    for rel, digest in rows:
        h.update(("%s %s\n" % (rel, digest)).encode("utf-8"))
    return h.hexdigest(), len(rows)


def bump(prev, digest, today):
    """A rewritten case keeps its machine, loses its old date, gains a revision.

    Without this, re-running the recorder after editing a case would launder the
    edit: same machine, same date, new digest, and nothing on the page would say
    the bytes had moved. The revision number is the visible trace.
    """
    prev = prev or {}
    changed = bool(prev.get("digest")) and prev.get("digest") != digest
    return {
        "recorded": today if changed else (prev.get("recorded") or today),
        "revisions": int(prev.get("revisions") or 1) + (1 if changed else 0),
    }


def _is_date(value):
    try:
        datetime.date.fromisoformat(str(value))
        return True
    except ValueError:
        return False


def origin_problems(root, ledger):
    """Everything that can be decided without asking anybody, decided."""
    problems = []
    if not isinstance(ledger, dict):
        return ["the ledger is not an object"]
    if ledger.get("schema") != SCHEMA:
        problems.append("unknown schema: %r" % (ledger.get("schema"),))
    cases = ledger.get("cases")
    if not isinstance(cases, dict):
        return problems + ["the ledger carries no 'cases' mapping"]

    on_disk = case_names(root)
    for name in on_disk:
        row = cases.get(name)
        if not isinstance(row, dict):
            problems.append("%s: no origin row" % name)
            continue
        if row.get("kind") not in KINDS:
            problems.append("%s: kind %r is not one of %s"
                            % (name, row.get("kind"), ", ".join(KINDS)))
        if not str(row.get("machine", "")).strip():
            problems.append("%s: no machine recorded, so its origin is a guess" % name)
        if not _is_date(row.get("recorded")):
            problems.append("%s: recorded %r is not a date"
                            % (name, row.get("recorded")))
        want, _ = manifest(root, name)
        if row.get("digest") != want:
            problems.append("%s: the case changed after its origin was recorded "
                            "(digest %s, this tree %s)"
                            % (name, str(row.get("digest"))[:16], want[:16]))
        if row.get("kind") == "generated":
            gen = str(row.get("generator", "")).strip()
            if not gen:
                problems.append("%s: says generated but names no generator" % name)
            else:
                full = os.path.join(root, gen)
                if not os.path.isfile(full):
                    problems.append("%s: generator %s is not on the tree"
                                    % (name, gen))
                elif _sha256_file(full) != str(row.get("generator_sha256", "")):
                    problems.append("%s: generator %s changed since the case was made"
                                    % (name, gen))

    for name in sorted(set(cases) - set(on_disk)):
        problems.append("%s: a row for a case that is not on the tree" % name)
    return problems


def read(root, ledger):
    """What the ledger can say, and what it still cannot."""
    cases = (ledger or {}).get("cases") if isinstance(ledger, dict) else None
    cases = cases if isinstance(cases, dict) else {}
    on_disk = case_names(root)
    names = [n for n in on_disk if isinstance(cases.get(n), dict)]
    rows = [cases[n] for n in names]
    verified = [n for n in names if cases[n].get("digest") == manifest(root, n)[0]]
    unknown = [n for n in names if cases[n].get("machine") == UNKNOWN_MACHINE]
    revised = [n for n in names if int(cases[n].get("revisions") or 1) > 1]
    return {
        "schema": (ledger or {}).get("schema"),
        "cases": len(on_disk),
        "rows": len(rows),
        "digest_verified": len(verified),
        "unknown_before_rule": len(unknown),
        "generated": len([r for r in rows if r.get("kind") == "generated"]),
        "revised": len(revised),
        "kind_counts": {k: len([r for r in rows if r.get("kind") == k]) for k in KINDS},
    }


def host_label(environ=None):
    """The machine a row is written on, named rather than assumed."""
    env = environ if environ is not None else os.environ
    if env.get("GITHUB_ACTIONS") == "true":
        return "github-actions %s" % (env.get("RUNNER_OS", "unknown").lower(),)
    return "local %s" % (os.name,)