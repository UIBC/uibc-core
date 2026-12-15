# Record contract benchmark: recommendation evidence records

Dated snapshot, 2026-12-15. This page compares record-contract shapes for
agent or maintenance evidence on an itemized ruler: what fields each shape
carries, how check outcomes are separated, whether the verdict scope travels
with the decision, and how corrections and replay are handled. It does not
assign a score and does not claim that one shape is "better" overall; the rows
below are facts a reader can re-check against the cited local files.

The in-toto Statement v1 and SLSA Provenance v1 rows were re-checked against
their current spec pages on 2026-12-15 (see Sources below); field names follow
the v1 schemas, not the renamed v0.2 terms. The AEE row is taken from the local
vendored statement in `fixtures/aee-record-binding/statement.json`. The AAC
row follows `docs/COMPETITORS.md` (measured 2026-11-18 / 2026-11-25) and was
not re-installed or re-run on this date.

## The ruler

| Capability | What it means here |
|---|---|
| Record identity | A stable record id, created timestamp, and subject binding. |
| Evidence binding | Readings/materials carried with or referenced by the record, with digest where applicable. |
| Outcome separation | A check that never ran, a skipped check, an errored check, and a ran-and-failed check are distinct states. |
| Scope with verdict | The decision names what it covers; a bare decision without its scope is treated as a misquote. |
| Freshness window | Evidence older than a declared decision window cannot support a proceed. |
| Append-only correction | A correction is a new record referencing the original; the original bytes are not rewritten. |
| Replay determinism | Re-running the same bytes reproduces the same decision, basis, and digest. |
| Negative control | A bundled mutant where a narrow check is lifted to general approval, and the checker flags it. |
| Readiness boundary | The record states that its verdict is a scoped reading, not operational readiness. |

## Shapes, itemized

| Capability | in-toto Statement v1 | SLSA Provenance predicate | AAC capsule | AEE observation vectors | `rec734` bundle |
|---|---|---|---|---|---|
| Record identity | Statement `_type`, `subject[]` with name + digest | Predicate under a Statement; `builder.id` and `buildType` identity | Capsule identity and payload envelope | `_type`, `subject`, predicate | `record_id`, `created_at`, `subject{name,version,digest}` |
| Evidence binding | Predicate-carried dependencies; the Statement layer itself binds `subject[]` by digest | `resolvedDependencies[]` and `byproducts[]` as ResourceDescriptors; `metadata` carries `startedOn`/`finishedOn` | Signed payload carried in the capsule | `observationRecords[]`; `batchRoot` | `readings[]` with `observed_at`, `source`, `kind`, optional digest |
| Outcome separation | Predicate-specific; statement itself does not enumerate check states | Predicate-specific; build definition and resolved dependencies | Verifier reports a capsule decision; internal check states are the verifier's | `attackResults[]` per attack; coverage `assessedClasses` / `outOfScope` / `routedElsewhere` | Per-check `status` ∈ ran / not_run / skipped / failed / error, paired with a closed-set `result` |
| Scope with verdict | Predicate defines its own claim | Build-provenance scope, not a maintenance verdict scope | Capsule holds the action record; scope follows the payload | Coverage classes declared separately from the result | `verdict.scope`, `coverage` ∈ whole_subject / subset, `scope_basis[]`; `general_approval` gated on whole-subject coverage |
| Freshness window | Not part of the Statement layer | Build timestamp in metadata | Anchor / witness timing in the transparency layer | Observation timestamps on records | `window{decision_at, evidence_max_age_seconds}`; stale readings rule out PROCEED |
| Append-only correction | Statements are signed; amendment is a new attestation | New attestation for a rebuild | New capsule / witness event | New observation batch | `correction{correction_of, reason, recorded_at, actor}`; original digest recomputed on replay |
| Replay determinism | Verifier recomputes statement digests | Re-derive from `buildDefinition` and `resolvedDependencies` | Re-verify the capsule bytes | Re-run vectors against the bundle | `tools/rec734_check.py` replays all records against `expected.json`; digest over JCS canonical bytes |
| Negative control | Vector corpora in upstream examples | Mutations are benchmark-specific | Hostile-input vectors (see `docs/COMPETITORS.md`) | Paired control / non-control vectors | `negative-control-scope-drop.json`, flagged `scope_drop` / `general_approval_overclaim` |
| Readiness boundary | Statement says what was attested; suitability is out of scope | Provenance does not certify a safe deployment | Capsule proves record binding, not operational safety | Vector result does not certify the agent | README states a verdict is a scoped reading, not operational readiness |

## Where this bundle's design choices come from

The `rec734` record extends the UIBC evidence-chain rules to a maintenance
recommendation rather than an identity decision:

- **Three-valued core, kept non-collapsed.** The UIBC verifier already reports
  PASS / FAIL / INCONCLUSIVE and refuses to invent a fact for what was not
  checked. This bundle keeps `not_run`, `skipped`, `error`, and `failed`
  distinct so an unexecuted check cannot be reported as a pass or folded into
  a failure.
- **Scope travels with the verdict.** Every report in this repository carries
  its scope; quoting a bare decision without the scope is a misquote. The
  bundle makes that explicit at the recommendation level: `scope`, `coverage`,
  and `scope_basis` are required, and `general_approval` cannot be set from a
  subset check.
- **Append-only corrections.** The failure corpus rule already says entries are
  never rewritten and a correction is a new entry referencing the old id. The
  record carries that rule as a field, and replay resolves the reference and
  recomputes the original digest.
- **Freshness is a record-level window.** The existing freshness module treats
  a first observation as INCONCLUSIVE and an older sequence as a regression.
  Here the window is declared per record, and a stale reading rules out
  PROCEED rather than being silently carried forward.
- **Replayable by a stranger.** The checker is stdlib-only, the expected
  verdicts are in `expected.json`, and the digest is over canonical bytes so a
  second implementation can re-derive it without UIBC-specific code.

## Limits, stated plainly

- This is a seven-record fixture bundle. It is not a large corpus, and the
  checker here is one implementation; agreement between two implementations
  would be recorded separately and is not claimed here.
- The record schema is a local draft shape. It has no submission standing, no
  DOI, and no external witness; see `docs/IMPLEMENTATION-STATUS.md` for the
  adoption boundary measured for this repository.
- A green replay on these fixtures means the bundled records match their
  registered expectations. It does not prove the checks are correct, that the
  asset is ready to operate, or that an outside reader would reach the same
  verdict.
- The in-toto Statement v1 and SLSA Provenance v1 rows were re-checked
  against their spec pages on 2026-12-15; the AAC row was not re-installed or
  re-run. Any number from `docs/COMPETITORS.md` keeps its measurement date
  cited there.

## Sources

Rows re-fetched over the network on 2026-12-15 (Linux host, no credentials):

- in-toto Statement v1:
  https://raw.githubusercontent.com/in-toto/attestation/main/spec/v1/statement.md
- in-toto ResourceDescriptor:
  https://raw.githubusercontent.com/in-toto/attestation/main/spec/v1/resource_descriptor.md
- in-toto Predicate layer:
  https://raw.githubusercontent.com/in-toto/attestation/main/spec/v1/predicate.md
- SLSA Provenance v1 (`predicateType` `https://slsa.dev/provenance/v1`):
  https://slsa.dev/spec/v1.0/provenance

Rows read from local files rather than fetched upstream:

- AEE: `fixtures/aee-record-binding/statement.json` (local vendored statement,
  predicateType `https://in-toto.io/attestation/adversarial-execution-evidence/v0.7`)
- AAC: `docs/COMPETITORS.md` and `docs/COMPETITOR-FACTS.json` (measured
  2026-11-18 / 2026-11-25)
