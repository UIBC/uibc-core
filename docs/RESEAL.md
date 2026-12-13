# Resealing is a sequence

Every generated artefact in this repository hashes another one:

```
gate reports ─┐
              ├→ export bundle ─┐
tamper corpus ┘                 ├→ transparency log → evidence index
                event log ──────┘
```

Nothing used to state that order. Round 64 measured what that costs: four
separate "stale" readings on a tree nobody had edited — the event log indexing a
refs report from before the last refs run, transparency leaves hashed before the
final commits, the tamper corpus describing an export bundle a later gate had
rewritten, and the portability report naming a bundle digest that no longer
existed. Every one of them was a producer that ran before the thing it reads.

    python tools/reseal.py --run      # run it until it stops moving (<=3 passes)
    python tools/reseal.py --check    # does the receipt still describe this tree?

## What is claimed, and what is measured

The order is not declared as a dependency graph. A hand-written graph is a
second copy of the truth and goes stale exactly like the artefacts do. Instead
the graph is **measured**: the tree is hashed before and after each producer, and
the files that moved are the ones that producer wrote. What the run then claims
is one sentence that can be falsified cheaply:

> Running the whole sequence again leaves the tree where the last run left it.

A merged tree can need more than two passes: the first repairs what the merge
left behind, and only then does a steady pass mean anything. The number of passes
is bounded at three and recorded in the receipt, because "run it until it stops
moving" with no bound is a way of never failing.

A producer that stamps the clock into its output on every run fails that
sentence. The transparency log failed it the first time this was tried: its head
carries the time of attestation, so rebuilding an unchanged leaf set moved the
file. The fix is in `transparency_gate.build` — a rebuild whose leaves are the
ones already on the tree prints `LOG UNCHANGED` and does not write, because the
stamp means *when this set of leaves was first attested*, not *when this file was
last touched*.

## The second claim: take the output away and it comes back

Convergence alone cannot say which bytes a step stands behind. A step that writes
nothing because its output is already there and a step that writes nothing because
it is broken look identical on a steady pass. So `--run` also does a wipe:

> Take a step's declared outputs away, run that step alone, and the tree must come
> back byte for byte, with nothing else moving.

This is what a `make generate && git diff --exit-code` check cannot see. A diff
compares the tree before and after regenerating; a producer that quietly reads its
own previous output out of the tree passes that comparison, because the previous
output is still on disk while it runs. With the output in a temporary directory
instead, the same producer produces nothing, and `--run` names it.

The wipe found two defects the moment it was switched on:

- **A gate was auditing its own output.** `docs/ACCESSIBILITY.md` is written by
  `tools/access_gate.py`, and `governance/i18n/pages.json` also listed it as a page
  that must exist and as the source of its own Chinese translation. With the page
  taken away the gate reported "declared page does not exist" — about a file it
  had just been asked to produce. Its drift counters were counting its own text
  too (`77 of 159 kept` versus `73 of 142`). A page cannot be evidence about
  itself: both the page checks and the drift table now skip the pages this suite
  writes, and the report says how many it skipped rather than quietly dropping
  them.
- **A written page was not declared.** `docs/I18N-DRIFT.md` is written by the same
  gate and was missing from its `writes` list, so the wipe saw it change as
  "collateral". The declaration is now complete, and a step that writes outside
  its declaration fails the run instead of looking fine.

One step is deliberately not wiped: the transparency log is append-only, and
wiping it would destroy the history it exists to attest. Its reason is recorded
in the receipt (`not_proved`), not left as a silent exception, and the receipt
check fails if a step is neither rebuilt nor excused with a non-empty reason.

The wipe is the one operation here that can damage a tree: killing it mid-step
leaves the declared files in a temporary directory. Every stash therefore writes a
pointer in the system temp directory before it takes anything away, and `--run`
puts those bytes back before it measures anything. That was found the hard way —
the first run of the wipe was killed by a five-minute command timeout and left
`docs/bundle-tamper.json` missing.

## The receipt

`governance/reseal-run.json` (`uibc-reseal-run/v1`) records the order that ran,
whether the second pass converged, any file that moved on it, what each step
declares it writes, which steps were rebuilt from their inputs byte for byte
(`proved`), which were excused and why (`not_proved`), and a sha256 for every
artefact the sequence is responsible for. `tools/check_prepush_obligations.py`
now asks `--check` before every push, so a tree whose reports no longer match
each other fails locally with the command that repairs it instead of failing
later on a machine that cannot explain it.

## What is deliberately not in the sequence

The outsider receipt. Sealing it needs the inventory committed first, because
the inventory is a tracked file that the receipt digests — so it cannot be a step
in a run that produces the very bytes that commit would contain. `tools/outsider_rerun.py`
says this itself, and `check_prepush_obligations` asks for it separately.

## The honest limit

`--check` verifies that the receipt still names the bytes that are here, and that
the recorded run converged. It does **not** re-run the producers: a tree where
two artefacts are mutually consistent but both wrong would still pass, and the
receipt cannot tell you that. Re-running the sequence (`--run`) is the only thing
that can, which is why the honest claim here is "the order was run and converged
on these bytes", not "these bytes are correct".