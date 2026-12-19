"""Merge the base branch, and say out loud which conflicts you are allowed to take.

    python tools/merge_main.py            # fetch, merge, auto-take derived conflicts
    python tools/merge_main.py --check    # would this merge be clean? changes nothing
    python tools/merge_main.py --rev X    # merge something other than origin/main

Round 66 was blocked for a day by a conflict list that contained nothing but
generated files: nineteen paths, every one of them an artefact some tool in this
repository writes. Resolving them by hand is not a decision -- the next gate run
overwrites the answer -- but resolving them *silently* would be, because the same
command would then also swallow a real conflict in the protocol code.

So the rule is a partition, and the partition is the whole point:

  * a conflict on a path the repository derives is taken from the other side and
    the tree is re-derived afterwards;
  * a conflict on anything else stops the merge before the worktree is touched,
    names the paths, and returns non-zero.

`--check` answers the same question without merging, using `git merge-tree`, so
"would this land?" can be asked on a worktree somebody else is using.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))

# Artefacts the gates write. The reseal steps declare their own outputs, so they
# are read from there rather than copied -- one list, one place to be wrong.
EXTRA = [
    "docs/COMPETITOR-GATE-PARITY.md", "docs/competitor-parity.json",
    "docs/COMPETITOR-GATE-PARITY.svg", "docs/parity-board.html",
    "docs/OUTSIDER-BOARD.html", "docs/OUTSIDER-FILES.txt", "docs/OUTSIDER-RERUN.md",
    "docs/REFS-DIRECT.md", "docs/refs-report.json",
    "docs/outsider-rerun-receipt.json", "docs/outsider-rerun-receipt.digest",
    "docs/outsider-rerun-receipt.digest.ots",
    "governance/case-origins.json", "governance/reseal-run.json",
]

# What to run after a merge that had to take a side. A derived file's content
# after a merge is meaningless until the gate that writes it runs again, which is
# why this tool resolves and stops rather than resolving and pretending.
REDERIVE = [
    "python tools/competitor_gate_parity.py --render",
    "python tools/refs_check.py --run      # only if citations changed",
    "python tools/reseal.py --run",
    "python tools/build_evidence_index.py --write",
    "python tools/outsider_rerun.py --inventory-write, commit, --run, --stamp",
]


def git(args, cwd=None):
    r = subprocess.run(["git"] + args, cwd=cwd or HERE, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def generated():
    """Every path this repository derives, from the steps that derive them."""
    import reseal as reseal_tool

    paths = set(EXTRA)
    for step in reseal_tool.STEPS:
        paths.update(step.get("writes", []))
    return paths


def supports_write_tree(cwd=None):
    """Does this git have `merge-tree --write-tree` (2.38 and later)?

    Before 2.38 `git merge-tree` is the three-argument form only, and asking for
    `--write-tree` prints its usage line and exits 129. That answer used to be read
    as "no conflicts", which is the one thing a merge check must never say wrongly.
    """
    rc, _out = git(["merge-tree", "--write-tree", "HEAD", "HEAD"], cwd)
    return rc == 0


def _trial_merge_conflicts(rev, cwd=None):
    """Conflicts from a real merge in a throwaway worktree, for old gits.

    `merge-tree --write-tree` cannot be used here, and the three-argument form
    prints a combined diff whose "changed in both" sections cannot tell a clean
    change from a conflicted one without re-implementing merge. So do the merge
    git would do, in a detached worktree of its own, and read the unmerged paths
    out of that worktree's index. Nothing in the caller's worktree is touched.
    """
    import shutil
    import tempfile

    sha_rc, sha_out = git(["rev-parse", rev], cwd)
    if sha_rc != 0:
        raise SystemExit("cannot resolve %s: %s" % (rev, sha_out.strip()))
    sha = sha_out.strip()
    tmp = tempfile.mkdtemp(prefix="merge-main-")
    added = False
    try:
        rc, out = git(["worktree", "add", "--detach", "-q", tmp, "HEAD"], cwd)
        if rc != 0:
            raise SystemExit("cannot open a trial worktree: %s" % out.strip())
        added = True
        rc, merge_out = git(["merge", "--no-commit", "--no-ff", sha], tmp)
        if rc == 0:
            git(["merge", "--abort"], tmp)
            return []
        rc, out = git(["diff", "--name-only", "--diff-filter=U"], tmp)
        if rc != 0:
            raise SystemExit("trial merge left no readable index: %s" % out.strip())
        paths = [line.strip() for line in out.splitlines() if line.strip()]
        if not paths:
            # A merge that failed for a reason other than content conflicts says
            # nothing about conflicts; saying "none" here would be a false clean,
            # so the failure git gave is carried up rather than swallowed.
            raise SystemExit("trial merge failed without naming a conflicted path: %s"
                             % merge_out.strip()[:400])
        return paths
    finally:
        if added:
            git(["merge", "--abort"], tmp)
            git(["worktree", "remove", "--force", tmp], cwd)
        shutil.rmtree(tmp, ignore_errors=True)


def conflict_paths(rev="FETCH_HEAD", cwd=None):
    """Paths that would conflict, read out of git without touching the worktree.

    `git merge-tree --write-tree --name-only` prints the merged tree, then the
    conflicted paths, then a blank line and prose. Exit 0 means the merge is
    clean and the list is empty.

    Where the installed git predates `--write-tree`, the same question is answered
    by a trial merge in a worktree of its own (`_trial_merge_conflicts`). Either
    way an answer that cannot be read raises instead of reporting a clean merge:
    git 2.34 prints "usage: git merge-tree ..." and exits 129, and round 91 found
    four tests in tests/test_merge_main.py that had been passing "no conflicts"
    off that usage line.
    """
    if not supports_write_tree(cwd):
        return _trial_merge_conflicts(rev, cwd)
    rc, out = git(["merge-tree", "--write-tree", "--name-only", "HEAD", rev], cwd)
    if rc == 0:
        return []
    if rc == 1:
        lines = out.splitlines()
        if not lines:
            raise SystemExit("merge-tree said 1 and printed nothing")
        paths = []
        for line in lines[1:]:
            if not line.strip():
                break
            paths.append(line.strip())
        return paths
    raise SystemExit("merge-tree said %d: %s" % (rc, out.strip()[:400]))


def partition(paths, derived=None):
    """Split conflicts into (take from the other side, stop and ask a human)."""
    derived = generated() if derived is None else set(derived)
    auto, manual = [], []
    for p in paths:
        (auto if p in derived else manual).append(p)
    return auto, manual


def main(argv=None, cwd=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="report the conflicts, change nothing")
    ap.add_argument("--rev", default="origin/main")
    ap.add_argument("--no-fetch", action="store_true")
    args = ap.parse_args(argv)

    if args.no_fetch:
        rev = args.rev
    else:
        rc, out = git(["fetch", "origin", args.rev.split("/")[-1]], cwd)
        if rc != 0:
            print(out.strip()[-400:])
            return 1
        rev = "FETCH_HEAD"

    rc, _ = git(["merge-base", "--is-ancestor", rev, "HEAD"], cwd)
    if rc == 0:
        print("MERGE UP TO DATE: %s is already in HEAD" % args.rev)
        return 0

    paths = conflict_paths(rev, cwd)
    if not paths:
        if args.check:
            print("MERGE CLEAN: nothing to resolve")
            return 0
        rc, out = git(["merge", "--no-edit", rev], cwd)
        print("MERGE CLEAN: %s merged, nothing to resolve" % args.rev)
        return rc

    auto, manual = partition(paths)
    print("MERGE CONFLICTS: %d derived (auto), %d not (%s)"
          % (len(auto), len(manual), "stop" if manual else "auto"))
    for p in auto:
        print("   derived      " + p)
    for p in manual:
        print("   NOT DERIVED  " + p)
    if manual:
        print("MERGE STOPPED: %d conflict(s) are not files this repository writes; "
              "a human has to look at them. Nothing was changed." % len(manual))
        return 2
    if args.check:
        print("MERGE AUTO-RESOLVABLE: every conflict is a derived file")
        return 0

    rc, out = git(["merge", "--no-edit", rev], cwd)
    if rc == 0:  # the prediction was wrong, or git resolved it by itself
        print("MERGE CLEAN: %s merged" % args.rev)
        return 0
    rc, out = git(["checkout", "--theirs", "--"] + auto, cwd)
    if rc != 0:
        print(out.strip()[-400:])
        return 1
    git(["add", "-A"], cwd)
    rc, out = git(["commit", "-s", "-m",
                   "merge %s: %d derived conflict(s) taken from the other side"
                   % (args.rev, len(auto))], cwd)
    print("MERGE OK: %d derived conflict(s) taken from %s, now re-derive:"
          % (len(auto), args.rev))
    for cmd in REDERIVE:
        print("   " + cmd)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
