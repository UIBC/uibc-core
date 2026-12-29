# PASSPORT-LAYER.md — one passport, three places it shows up

Version 2.0 · 2026-12-28 · Owner: Xinghua Zhao (Steven Zhao) · ORCID 0009-0001-0512-1237

> Version 1.0 of this page said the passport is "implemented in `nomos-agent`". That was wrong and
> it is corrected here: the passport is **LGD Passport** (`lgd-passport`, Python + TypeScript).
> What lives in `nomos-agent` is one *profile* of it, not the passport itself.

## 1. The three entities, and which one is the passport

| Entity | Where | What it is | Version identity |
|---|---|---|---|
| **LGD Passport** — the passport | `lgd-passport` tree (`src/lgd_passport/`, `js/lgd_passport_ts.mjs`, `vectors/`, `interop/`) | the credential itself: issue / verify offline / delegation chain / Token Status List / revocation list / identifier resolution | `pyproject.toml` = 2.0.2 in the tree; **2.0.3** built (`lgd_passport-2.0.3-py3-none-any.whl` + sdist) and on the index |
| **Normative + corpus** | this repository | what a passport must contain, which checks are mandatory, the verdict each failure produces, the forward-compatibility rule, the corpus | `0.6.0` (this tree) |
| **Task profile** | `nomos-agent` | `nomos.passport-claim/1`: a passport-shaped claim bound to one work order — ticket digest, five checks, four negative controls | `0.98.0` (that tree) |

**One passport, three roles.** The passport is not re-invented in each tree; the trees hold different
*roles* of it. A reader who wants "what is a passport" reads this page; who wants the code installs
`lgd-passport`; who wants "what does a passport look like when bound to a ticket" reads the profile.

## 2. What is measured, and where

`tools/lgd_six.py` runs the passport against the **same six checks** `docs/PASSPORT-MATRIX.md` uses on
the five vendor systems, with every expectation declared before the run (fixed clock `1770000000`):

| Check | Declaration | Observed | Evidence line |
|---|---|---|---|
| C1 signature verifies offline | PASS | **PASS** | `verify_passport` with pinned trust roots, no network |
| C2 content binding | REJECT | **REJECT** | one field changed → `SIGNATURE_INVALID` |
| C3 canonicalisation deterministic | SAME_BYTES | **SAME_BYTES** | key order shuffled, same bytes; awkward numbers identical |
| C4 identifier resolvable | SPLIT | **SPLIT** | `IDENTIFIER_MALFORMED` → `IDENTIFIER_UNRESOLVABLE` → `RESOLVED` |
| C5 revocation traceable | VERIFIABLE | **VERIFIABLE** | signed list verifies offline and carries the jti; over-age query → `REVOCATION_STALE` |
| C6 third party can run it | UNMEASURED | **UNMEASURED** | installable artifacts exist; **no unrelated party has run it** → ◐ |

C6 is the one that cannot be written by this repository about itself. It stays ◐ until someone with no
relationship to us runs it and sends back the output.

## 3. The split that keeps us honest

- **Spec here, results elsewhere.** No page in `uibc-core` reports a pass rate of a passport
  implementation as if it were conformance. `PASSPORT-MATRIX.md` judges **vendors**; `lgd_six.py`
  judges **us** and says so in its own output line.
- **Profile is not a second passport.** `nomos.passport-claim/1` may narrow what a passport carries
  (a ticket digest, a scope subset) but must not invent a competing credential format. Where the two
  disagree, LGD Passport wins and the profile is the thing that changes.
- **Versions never cross.** `0.6.0` here, `2.0.3` there, `0.98.0` in the profile tree: three
  identities, never quoted for each other.

## 4. Unified plan (in this order)

1. **Six checks into the matrix as a marked sixth row** — `lgd_six.py` output, labelled "our own
   system, self-run", so the parity table stops silently excluding us. *Not done yet.*
2. **Profile on the passport** — re-express the task claim as a profile over `lgd_passport` issuance
   instead of a parallel claim format; the four negative controls move to the passport's verdict
   vocabulary. *Not done yet; needs a decision, because it changes the profile's bytes.*
3. **Passport cases into the corpus** — the five mandatory cases (unbound ticket, scope escalation,
   lifetime over parent, revoked, unknown field → `INCONCLUSIVE`). *Not done yet.*
4. **One archival identity** — the passport's own DOI/version record, so that "which passport" has a
   citable answer. *Not done; external action.*

Steps 1–3 are local. Step 4 is external and needs explicit approval like every other outward act.

## 5. Current state, measured 2026-12-28

- `lgd-passport` tree: `pyproject.toml` 2.0.2; published build 2.0.3; TS companion present; parity
  tool `tools_parity_check.py` present; **not installed in the Python used for this measurement** —
  `lgd_six.py` imports it from `src/` via `PYTHONPATH`.
- `uibc-core`: 0.6.0, version gate `GATE PASS`, `STATUS.md` `CURRENT`; `conformance/` has **no
  passport cases yet**.
- `nomos-agent`: `nomos.passport-claim/1`, 28 passports / 6 shards in the scale run, four negative
  controls green — **author-run, not third party**.
- No tree has a third-party run of anything passport-shaped. Nothing here may be quoted as
  "independently verified".

## 6. Chinese page

[PASSPORT-LAYER.zh-CN.md](PASSPORT-LAYER.zh-CN.md) — same content; if the two disagree, this page is
the one that is wrong and must be fixed.
