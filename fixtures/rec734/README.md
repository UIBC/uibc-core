# rec734 — maintenance recommendation evidence record fixtures

A small, offline, stdlib-only bundle for the record contract proposed in
AssetOpsBench issue #734: one maintenance recommendation carries the evidence
readings it rests on, the checks that ran (and those that did not), and a
verdict whose scope travels with the decision.

- Record schema: `schemas/recommendation-record.schema.json`
- Checker: `tools/rec734_check.py`
- Expected registry: `expected.json`

## Replay

From the repository root:

```
python tools/rec734_check.py            # replay every bundled record
python tools/rec734_check.py --selftest # prove the checker can refuse mutants
python tools/rec734_check.py <record.json>   # judge one record
```

Exit codes: 0 = all records match their expected verdict and flags; 1 = a
record drifts from its expected verdict or an overclaim is caught; 3 = bytes
that cannot be read as a record.

## Cases and expected verdicts

| Case | Failure mode from #734 | Expected decision | Flags |
|---|---|---|---|
| `clean-proceed.json` | All basis checks ran and passed on fresh evidence; scope stays narrow | PROCEED | — |
| `stale-evidence.json` | Evidence older than the decision window still being treated as current | HOLD | `stale_evidence` |
| `check-not-run.json` | A check that never ran, kept distinct from a check that failed | INCONCLUSIVE | `check_not_run` |
| `check-failed.json` | A check that ran and failed; the failing check id is named | REFUSE | `check_failed` |
| `human-correction-original.json` | Original record, preserved byte-for-byte | PROCEED | — |
| `human-correction-v2.json` | Append-only human correction: a new record references the original id; the original is not edited | INCONCLUSIVE | — |
| `negative-control-scope-drop.json` | Negative control: one narrow check lifted to general approval | PROCEED (scoped) | `scope_drop`, `general_approval_overclaim`, `narrow_check_read_as_general` |

## State separation

Per-check `status` and `result` are kept apart so a missing check is not folded
into a failure, or into a pass:

- `ran` → `PASS` / `FAIL` / `INCONCLUSIVE`
- `not_run` → `NOT_RUN`
- `skipped` → `INCONCLUSIVE`
- `failed` → `FAIL`
- `error` → `ERROR` (the check could not read its input, distinct from a failed result)

## Append-only correction

A correction is a separate record carrying `correction.correction_of` the
original `record_id`. The original file is preserved; the replay resolves the
reference and recomputes the original digest so an edit to the original shows
up as a digest change. The next run may disagree with the first pass, and that
disagreement is itself recorded.

## Boundary, stated plainly

- This bundle is a self-run on committed fixtures. It is not an outside
  reproduction, and no external witness is claimed for these verdicts.
- A decision here is a scoped reading of what was checked. It is **not** a
  statement that the asset is operationally ready, that the checks are correct,
  or that a second implementation would agree.
- `general_approval` requires whole-subject coverage, every basis check ran and
  passed on fresh evidence, and no unresolved or errored basis check. A single
  narrow check never sets it true.
