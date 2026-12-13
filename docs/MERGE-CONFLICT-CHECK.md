# The merge check: a usage line must never answer "clean"

`python tools/merge_main.py --check` asks git whether a merge would conflict, and the
answer decides whether a human is called. Getting that answer wrong in the quiet
direction is the worst failure this repository can have: a conflict nobody was told
about.

## What was wrong

`conflict_paths()` ran:

```
git merge-tree --write-tree --name-only HEAD <rev>
```

`--write-tree` arrived in **git 2.38**. On the machine this repository is reviewed on
(git **2.34.1**) that argument does not exist, so git printed

```
usage: git merge-tree <base-tree> <branch1> <branch2>
```

and exited 129. The function then took `lines[1:]`, found nothing after the first line,
and returned `[]` — the same value a clean merge returns. Measured on a throwaway repo
with a real conflict on `docs/a.html`:

| | answer |
|---|---|
| real state | 1 path in conflict |
| old `conflict_paths("other")` | `[]` — "no conflicts" |
| `git merge-tree --write-tree` exit code | 128–129, body is the usage line |

`tests/test_merge_main.py` had four tests red because of this, and they were red before
round 91's change, not after.

## What it does now

1. **`supports_write_tree()`** — probes once by merging `HEAD` with itself and checking
   the exit code. `HEAD`-with-`HEAD` is a clean merge on any git, so exit 0 means the
   modern form is there.
2. **Modern git** — unchanged: exit 0 → no conflicts; exit 1 → read the paths after the
   merged-tree line; any other exit status → raise with git's own message (previously an
   unexpected status could still fall through to a partly-read list).
3. **Old git** — `_trial_merge_conflicts()`: do the merge git would do, but in a
   **detached worktree of its own** (`git worktree add --detach`), read the unmerged
   paths from that worktree's index (`git diff --name-only --diff-filter=U`), then abort
   and remove the worktree. The caller's worktree is not written to, not left with
   conflict markers, and the trial worktree is always cleaned up in a `finally`.
4. **An unreadable answer raises** — a merge that fails without naming a conflicted path
   carries git's output up instead of reporting an empty list.

The three-argument legacy form was considered and rejected for step 3: it prints a
combined diff whose `changed in both` sections cannot distinguish a clean change from a
conflicted one, so parsing it would mean re-implementing merge badly. A real merge in a
throwaway worktree asks git the actual question.

## Readings (git 2.34.1, round 91)

| Case | Answer |
|---|---|
| real conflict, one path | `['docs/parity-board.html']` |
| clean divergence (other side moves a file) | `[]` |
| fallback forced by monkeypatch | same path named, worktree status unchanged, no `<<<<<<<` left, no `merge-main-` worktree registered |
| simulated `usage:` answer with non-zero status | `SystemExit`, message carries the usage line, never `[]` |
| trial merge failing for a non-content reason | `SystemExit` carrying git's fatal message |
| revision that does not exist | `SystemExit` |

`tests/test_merge_conflict_check.py` — 9 tests. Before the change: 8 failed, 1 passed
(the one that passed only asserts the probe returns a bool). After: 9 passed.
`tests/test_merge_main.py` went from 3 passed / 4 failed to 7 passed.

## Still not covered

- Rename and directory-rename conflicts are whatever the trial merge reports; nothing
  here verifies them specially.
- The check is O(one merge). On a repository this size that is under a second, but it is
  not free, which is why the modern form stays the preferred path.
