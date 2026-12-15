# Benchmark 2026-12: standards cluster and harness discipline

_Read-only survey, 2026-12-14. Compiled from publicly readable sources on that date. It is a map of who is ahead on what, and of what this repository could adopt next. It is **not** a conformance claim, **not** a statement that this repository has overtaken anyone, and **not** an endorsement of any draft below. Where a source could not be read, the row says so and is not counted as a pass._

Status vocabulary used here, same as elsewhere in this repository:

| word | meaning |
|---|---|
| `PASS` | the artefact was fetched and the quoted sentence is in it |
| `REACHABLE-NOMARK` | the page loaded but the specific claim was not found in it |
| `UNKNOWN` | not fetched, or fetched and not understood — never counted as a pass |
| `SKIP` | out of scope for this survey |

## A. The SCITT agent-evidence cluster (six profiles, one architecture)

All six profile the same IETF SCITT architecture; the differences are which artefact they standardise and how narrow a claim they are willing to sign.

| draft | artefact | the claim it makes | what it says it does **not** prove | reachability |
|---|---|---|---|---|
| `draft-noa-scitt-ai-agent-receipt` | per-action receipt: canonical JSON + hash chain, bare or `COSE_Sign1` | this is a tamper-evident, signature-verifiable record of the action, principal class, policy identity and recorded verdict; registrable for an inclusion proof | agent was correct, safe or wise; inputs true or complete; a named approver authorised this action beforehand; a downstream controller succeeded; a physical effect happened. Policy replay is explicitly out of scope | `PASS` |
| `draft-thaha-scitt-agent-execution-evidence` | execution receipt at every decision point, including blocked and refused calls; admission records at the receiving operator; cross-operator linking | binds registered identity, declared capabilities, risk-based assessment and supervised status to a hash-chained record of every call | an accreditation scheme, a universal risk classification, an identifier scheme, a policy language | `PASS` |
| `draft-mih-scitt-agent-action-capsule` | action capsule: digest-committed record with verdict-level disposition (`executed`/`blocked`/`denied`/`errored`/`timed out`), deterministic constraints evaluated, committed effect vs dispatched attempt, honest human-in-the-loop flag | the capsule id and each producer envelope verify independently; a receipt makes it transparent | that the effect was desirable; that the human flag is truthful beyond the issuer's recording of it | `PASS` |
| `draft-munoz-scitt-permit-profile` | pre-execution authorisation record (permit), plus closure record carrying a dispatch digest | a policy-evaluated allow/deny/challenge decision bound to the canonical bytes of the request it authorises; attenuation between a child permit and its parent | a delegation protocol; a policy language; that the policy was a good policy | `PASS` |
| `draft-emirdag-scitt-ai-agent-execution` | `AgentInteractionRecord`; operator as issuer, independent custodian as transparency service; redaction receipts; compliance mappings (EU AI Act Art. 12/19, DORA, NIST AI RMF, MAS, PCI DSS, MiFID II) | independently verifiable, tamper-evident record of material agent actions | that the mapped control was *implemented*, only that the record shape carries the fields the mapping needs | `PASS` |
| `draft-wilder-scitt-physical-site-engage-receipt` | five-part vocabulary: site, operator/actor, engagement window, TEE attestation evidence, adapter write-in; registry of TEE classes | engagement happened in a window, on a named environment, as recorded | that the site owner consented to the specific effect; that an unregistered environment behaved as claimed | `PASS` |

Sources, all plain `https://`, read on 2026-12-14:
`datatracker.ietf.org/doc/draft-noa-scitt-ai-agent-receipt`,
`www.ietf.org/archive/id/draft-thaha-scitt-agent-execution-evidence-01.html`,
`www.ietf.org/archive/id/draft-mih-scitt-agent-action-capsule-05.txt`,
`www.ietf.org/archive/id/draft-munoz-scitt-permit-profile-01.html`,
`datatracker.ietf.org/doc/draft-emirdag-scitt-ai-agent-execution/01/`,
`www.ietf.org/archive/id/draft-wilder-scitt-physical-site-engage-receipt-07.txt`.

### Where this repository stands against them

Three statements only, each checkable against the files named:

1. **Refuse-by-default on undeclared evidence** — we already do this (`format v2`, commit `93b6f3c0`); noa and thaha reach the same rule from the opposite direction ("optional field absent is not tampering", "a blocked call is still a record").
2. **A blocked or refused action is evidence, not a null result** — mih states this as the point of a capsule. Our corpus already carries refusal cases; what we do not have is a *named* category in the verdict vocabulary that says "the gate worked and that is the finding".
3. **One recorded axis sits inside this repository's scope, while two axes remain behind.** Recorded here: policy replay is in scope here and explicitly deferred by noa. Behind: registration in a transparency service (all six assume one; we have an anchor chain but not a service), and container-level crypto — no CBOR, no `COSE_Sign1`, so we cannot reject a non-canonical CBOR encoding we never parse.

That third point is the honest reading of `docs/SCITT-CROSSWALK.md` (`have=3, partial=8, absent=6, ours_only=1`), and this survey does not move those numbers.

## B. Agent benchmarks: the maintainers' own post-mortems are the useful part

Scores are self-reported by the harness or the submitter almost everywhere, so the survey treats scores as context and methodology as the finding.

| harness | what it measures | the discipline worth copying |
|---|---|---|
| GAIA / GAIA2 | general assistant tasks; GAIA2 adds asynchronous, event-driven environments with a write-action verifier, and reports no single model dominating | action-level verification, and cost–time–accuracy reported together rather than accuracy alone (`arxiv.org/pdf/2602.11964v1`) |
| OSWorld / OSWorld-Verified | 369 desktop tasks, each graded by a script; human 72.36% | a *verified* variant exists because more than 300 fixes were needed after 400 hours of checks (`rillor.com/insights/pdf/what-agent-benchmarks-measure.pdf`) |
| τ² / τ³-bench | tool-use dialogues, scored with pass^k over repeated trials | pass^k exposes run-to-run instability that a single pass@1 hides |
| SWE-Bench Pro (2026 revision) | repository-level coding | 480 cases repaired or retired in about a year — and the repairs are released |
| AgentMemBench, StreamMemBench, DolphinBench | memory: recall, evidence use, feedback reuse, action-level signals | fixed model + greedy decoding + fixed sample set; with/without-history double runs as a solvability gate; footprint and latency disclosed beside accuracy |
| AML Cycle 2 (agent memory leaderboard) | nine capability axes, open-source and commercial split | protocol, prompts, judge model and aggregation fixed inside one release, so a score is comparable to a named version |

The cross-cutting rules that the audits converge on, in their words rather than ours: grade in a clean container; version the benchmark and release every grade; hold out or refresh tasks against model releases; score the cases where the agent should fail; include a trivial-agent baseline and a no-model baseline; report statistical significance; and log review, because a reviewer reading logs found problems in HAL and CORE-Bench that the scores did not show.

### Where this repository stands

- We already carry the two baselines the audits ask for, as corpus properties rather than as reporting habits: a verifier that answers `PASS` to everything scores **6/58**, and refusing nothing does not pass. That is the "no-model baseline" and the "trivial baseline" in one artefact.
- We do **not** publish pass^k, confidence intervals, or cost/latency beside the case count. Our number is a corpus property (58 cases, `strict 58/58`), not a capability score, which keeps us honest — but it also means a reader comparing us to a leaderboard cannot place us on that axis at all.
- We do **not** run a solvability gate of the with/without-history kind, because our cases are structural mutations, not tasks. The equivalent question here is: *would a correct package still be refused by our own mutation?* That is answered per case by the same-shape positive twin rule already in the RFC 9162 corpus; this is the repository's counterpart to the benchmark solvability check.

## C. Six things this survey proposes, none of them done

Each item names the file that would change and the command that would decide whether it worked. Nothing below has been implemented, and none of it is a claim.

| # | proposal | where | acceptance |
|---|---|---|---|
| 1 | a verdict category that names a blocked action as a finding | verdict vocabulary + one case | a case whose expected result is that category, plus its same-shape positive twin |
| 2 | `null` versus absent, as bytes: canonical encoding, digest and signature differ, and both must be rejected as substitutes for each other | `schemas/case-record.schema.json` plus two cases | two cases that differ only in that byte, both refused against the twin |
| 3 | cross-chain splice refusal: two individually valid chains must not compose | rule table | a splice case and a refusal reason distinct from "invalid signature" |
| 4 | evidence-type registry: an undeclared type fails closed rather than folding into an existing value | rule table | a case with an unregistered type, refused for that reason |
| 5 | report a case-count number only beside its uncertainty statement | `tools/status_page.py` | `--check` green with the new line, or the line is not added |
| 6 | add the two SCITT rows we are furthest behind on (transparency-service registration, container-level crypto) as named absent rows | `docs/SCITT-CROSSWALK.md` | `python tools/check_scitt_crosswalk.py` still exits 0 and the counts change by exactly the added rows |

Items 1–4 are evidence-format work; 5–6 are reporting work. Items 5 and 6 are the ones that could be done without touching the corpus, and are therefore the cheapest first moves.

## D. Boundaries of this survey

- No third party was contacted, no issue was opened, no draft was commented on, no code was pushed as part of producing this file beyond the file itself.
- Scores attributed to harnesses or submitters are recorded as what they are — self-reported — and are never counted here as independent reruns.
- Three of the six drafts were read only in their `-01`/`-03` form as archived on 2026-12-14; a later revision invalidates the row's status, not its shape.
- `UNKNOWN` and `SKIP` never count as `PASS`. Where this repository is behind, the row says so.
