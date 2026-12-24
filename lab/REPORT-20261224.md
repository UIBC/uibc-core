# Lab intake report

Cases: 4 — answered 3, open 1, held 0. Ran as declared: 3 of 4.

| id | layer | status | ran | exit | artefact | raised by |
|---|---|---|---|---|---|---|
| evidence-byte-producer | evidence | answered | yes | 0 | `tools/gen-sbom.py, tools/build_parity_table.py (our side); four build scripts (their side)` | Lars Kroehl <lars@moltrust.ch> |
| evidence-quarantine-append | evidence | open | no | — | `docs/outsider-rerun-receipt.json + governance/reseal-run.json (append, never rewrite)` | Deonté O’dell Watts <deonte@goodshyt.fun> |
| gates-fold-declared-domain | gates | answered | yes | 0 | `uibc_core/anchor.py resolve() - four refusal branches` | Chris <chopmob@gmail.com> |
| gates-two-names-absence | gates | answered | yes | 0 | `uibc_core.verdicts / verdict-gates vocabulary` | Konrad Gruszka <kontakt@b7n0de.com> |

## evidence-byte-producer — Is a 100-file diff on Windows a patch problem or a byte-producer problem, and does the same fix close both the newline and the encoding calls?

- layer: evidence
- raised by: Lars Kroehl <lars@moltrust.ch>, message `<41546BC1-787C-467B-B2FC-C963406A546E@moltrust.ch>`, arrived 2026-12-23T10:22:28Z
- artefact: `tools/gen-sbom.py, tools/build_parity_table.py (our side); four build scripts (their side)`
- command: `python -c b=open('sbom.spdx.json','rb').read(); p=open('docs/PARITY-TABLE.json','rb').read(); print('sbom CRLF', b.count(b'\r\n')); print('parity CRLF', p.count(b'\r\n'))`
- status: answered
- coverage: declared 2 (newline translation on write, encoding default on write), caught 2 (all)
- measured: exit 0 (as declared), stdout sha256 `e7851f23b03bec87`
- resolution: Both writers now emit LF explicitly, and the same class was closed on their tree (encoding+newline at four call sites): 100 files before, 0 after, productions unchanged. Reported as one claim, not as a newline bug plus an encoding bug.

## evidence-quarantine-append — When a vector is quarantined, should a decision that merely cited it fall, while a decision that was independently supported stands — and where does the reassessment live?

- layer: evidence
- raised by: Deonté O’dell Watts <deonte@goodshyt.fun>, message `<1798034887120910396.1798034887@goodshyt.fun>`, arrived 2026-12-23T14:08:32Z
- artefact: `docs/outsider-rerun-receipt.json + governance/reseal-run.json (append, never rewrite)`
- status: open
- measured: not executed: status=open
- resolution: Accepted as a spec: the A/B pair is the test, and the reassessment is appended with a link to the original receipt; the original keeps its bytes even where it relied on the defective expectation. Open because the A/B pair is not yet two cases in the corpus, and calling it answered would be a claim without a run.

## gates-fold-declared-domain — A fold caught by one case proves reachability, not that the fold tests the fault it names; should G2 fail when a fold's declared domain is not fully caught?

- layer: gates
- raised by: Chris <chopmob@gmail.com>, message `<6b2bf465.11635741.7618f.1b1e@mx.google.com>`, arrived 2026-12-23T16:18:52Z
- artefact: `uibc_core/anchor.py resolve() - four refusal branches`
- command: `python tools/anchor_fold_domain_check.py`
- status: answered
- coverage: declared 4 (proof missing, proof present but naming another subject, proof present but belonging to another index, proof present but wrong shape), caught 4 (all)
- measured: exit 0 (as declared), stdout sha256 `219f9eec1ac985aa`
- resolution: Chris's rule applied to the fold it was about: four named situations, four hostile anchors, each refused with its own reason rather than merely refused. The check would exit non-zero if two situations collapsed onto one problem string, because that would mean one branch is doing two jobs. Building the fixtures corrected one of our own claims: 'proof for another subject' is two situations, not one - an anchor naming a leaf the set does not hold at that index, and an anchor carrying a valid proof for a different index - and the code refuses them for different reasons, so the domain is four, not three.

## gates-two-names-absence — Does ABSENT carry a required reason, and is NOT_RUN a different silence rather than the same one spelled twice?

- layer: gates
- raised by: Konrad Gruszka <kontakt@b7n0de.com>, message `<93Ym8U6Imfs14cfsDOzvMvD0QRjc6vkUByQpn_u4fFr7LFFEaZfBHrpZgpYGdRkRWXY5_qJd62-CI0rzbty9NZ0Y5IHFFaVvkqygmODpUig=@b7n0de.com>`, arrived 2026-12-23T09:17:53Z
- artefact: `uibc_core.verdicts / verdict-gates vocabulary`
- command: `python -m uibc_core.cli verify examples/sample-package`
- status: answered
- coverage: declared 2 (absence because evidence is unreachable, absence because the check never ran), caught 2 (all)
- measured: exit 0 (as declared), stdout sha256 `49f5a791954472b6`
- resolution: Two names adopted: ABSENT+not_obtained (evidence unreachable) and NOT_RUN+not_run (check never happened). The comparator gains the rule that a record without expected_reason fails on any reason present, so ACCEPT carrying a reason is testable. The command above is the shape of the evidence a reader can run: one statement, one exit code, no key needed.

