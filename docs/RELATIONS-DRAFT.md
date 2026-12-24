# Where the relations draft lives (pointer, not a copy)

`drafts/` in this repository pins its membership in
`anchors/20261117_public_drafts.sha256`, and `reseal-gate` refuses any pull request that
changes a pinned file without re-sealing. An earlier attempt of mine put a copy of
`draft-zhao-verdict-relations-05.xml` into `drafts/` and was refused for exactly that
reason, plus a missing DCO trailer. Both were my errors.

So this file is a pointer instead of a copy, and it changes nothing that is hashed.

## The draft

| | |
|---|---|
| name | `draft-zhao-verdict-relations-05` |
| what it defines | what a verdict over a relation is allowed to say — `ACCEPT`, `ACCEPT_WITH_FINDING`, `REJECT_WITH_REASON`, `NOT_EVALUABLE` — and why an absent relation is not a pass |
| archive | https://www.ietf.org/archive/id/draft-zhao-verdict-relations-05.xml |
| status | passed Datatracker submission checks 2026-12-24 (submission 174881); archive copy still pending at the time of writing |
| family | `draft-zhao-verdict-relations-00 … -05`, plus `-scitt-mapping`, `-closure`, `-pit`, `-dispatch` |

## Why the pointer belongs in this repository

`conformance/` and the 0.4/0.5 result vocabulary already behave the way the draft
specifies. A reader of the Lab results should be able to reach the norm that names that
behaviour without leaving the ecosystem — and a reader who *disagrees* with the vocabulary
should be able to find the sentence to argue with, which is the whole point of writing it
down.

## What this pointer is not

- Not endorsement: this repository does not adopt the draft and does not claim conformance.
- Not third-party adoption: a pointer file is not a citation from anyone outside.
- Not a substitute for the archive: if the two ever diverge, the archive wins.

Signed-off-by: Xinghua Zhao <zhaoxinghua09@gmail.com>
