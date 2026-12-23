# Release record — uibc-core 0.5.9

Written to satisfy `VERSIONING.md` §3. A release missing any of the seven fields is not published; this
document exists so that rule has an instance rather than an intention.

- **Version**: 0.5.9 (patch)
- **Date**: 2026-12-23
- **Tree**: `UIBC/uibc-core` `main` at `e529f7d42e33c5b19574b4454a97ae14ea12d643`, branch `feat/0.5.9-entry-points`
- **Why patch, not minor**: the change is in the console-script entry point of `uibc_core.mcp_server`
  (argument handling, terminal refusal, empty-stream exit code). None of the five protocol elements in
  `VERSIONING.md` §1 is touched: envelope structure, per-item digest chain and root, seal format and
  `key_id` derivation, the three-valued verdict vocabulary, and the missing-element-is-INCONCLUSIVE
  precedence rule are all unchanged, and §2 allows a patch to change tooling but never a verdict.
- **Why not 0.6.0**: 0.6.0 is reserved for putting the four verdict gates into the package as
  `uibc_core.verdicts`. That is a capability, not this.
- **Why not a major**: a major is what "three values become four" would be, because §1 names the
  vocabulary itself. Not done here.

## 1. Backward Compatibility — yes

A 0.5.9 verifier validates 0.5.8 artifacts, and the corpus is byte-identical across the two versions.
Measured, not asserted: the two conformance archives were compared member by member.

| | 0.5.8 | 0.5.9 |
|---|---|---|
| members | 462 | 461 |
| byte-identical members | — | **459** |
| differing members | — | 2 (`run.py`, `uibc_core.pyz`) |
| case files differing | — | **0** |

Of 461 members, 459 are byte-identical to 0.5.8; the two that differ are the runner and the embedded
verifier, which carry the version string. The one member removed is `uibc_core.sha256`, a sidecar the
0.5.8 builder emitted and the current one does not. **No case byte changed.**

The archive was also run as a stranger runs it, on 2026-12-23, unzipped into an empty directory,
`PYTHONPATH` empty, nothing installed: `strict 58/58`, `receipt.json` written, exit 0.

## 2. Forward Compatibility — INCONCLUSIVE, never PASS

No new field was added to the envelope, so the §4 negative test ("a new field must make an older
verifier return INCONCLUSIVE") has nothing new to cover. What did change is the runner, and an older
runner reading a 0.5.9 archive reads a verifier that reports `verifier_version 0.5.9` while the runner
expects its own; the archive README states the version it carries, and `uibc_core.pyz` reports its own
version at run time rather than inheriting one from the folder name.

## 3. Breaking Changes — none

No CLI flag removed, no subcommand renamed, no JSON field renamed. `uibc` is untouched. The two
MCP-named console scripts gain behaviour they did not have (see §6).

## 4. Deprecation — none

Nothing is deprecated by this release.

## 5. Migration — nothing to run

`pip install -U uibc-core` is the whole migration for a caller. For a CI job pinned to `v0.5.8` as a
composite action, nothing changes: the action contract (inputs, three outputs, exit codes) is
identical, and the tag stays where it is.

## 6. Security Impact — one silent failure closed, one exit code introduced

Before this release, `uibc-mcp` and `uibc-core` — the two installed names for the MCP server — exited 0
having printed nothing at all when handed `--help`. An installed program that answers "what is this?"
with silence is a silent failure of exactly the kind this repository catalogues: the caller cannot tell
"no options" from "broken install". Measured 2026-12-23 on the 0.5.8 wheel from PyPI: `--help` → exit 0,
no output. Measured on the 0.5.9 wheel: `--help` prints usage and exits 0, `--version` prints
`uibc-core 0.5.9`, an unrecognised argument exits 2 with a reason on stderr, an interactive terminal is
refused with exit 2 instead of blocking forever on a stream that will never arrive, and a pipe that
closes without a single byte exits **3** with a reason on stderr. stdout never carries a non-JSON-RPC
line, so the transport stays clean.

## 7. Interoperability Test — which corpus, on what, with what result

| item | value |
|---|---|
| corpus | `conformance/uibc-conformance-0.5.9.zip`, 858,356 B, `sha256:38a140423061a1e515924347edd6fc8e9078509e3ea800d5a2e09fb70756c130` |
| cases | 58, byte-identical to 0.5.8 (459/461 members match) |
| run | unzip → `python run.py`, empty directory, `PYTHONPATH` empty, Python 3.13, nothing installed |
| result | `strict 58/58`, receipt written, exit 0 |
| wheel | `uibc_core-0.5.9-py3-none-any.whl` |
| sdist | `uibc_core-0.5.9.tar.gz` |
| second implementation | `tools/independent_grading.py` grades the 58 published cases against the second implementation under `python -I` with an import blocker; result recorded in `docs/INDEPENDENT-GRADE.md` |

## 8. What 0.5.9 fixes that is bigger than the entry point

The installable 0.5.8 and the repository 0.5.8 were **two different trees**: the PyPI wheel carries an
868-line `cli.py`, the repository 2094. That defect is `CORE-007` in `docs/RESILIENCE.md`, and it is why
`docs/INVARIANTS.md` has to warn readers that a documented flag does not exist in the package they
installed. 0.5.9 removes the gap by construction rather than by note: measured on the installed 0.5.9
wheel on 2026-12-23, `uibc_core/cli.py` is **2610 lines**, identical to the repository's `cli.py` at
`e529f7d`. Whatever a reader installs is now the tree this record names.

## 9. Provenance — stated, because it is absent

The upload is made with a long-lived PyPI API token, the same mechanism that produced 0.5.0–0.5.8.
There is still no trusted-publisher entry for this repository on PyPI, so **0.5.9 will also carry no
provenance attestation**, and `python tools/check_pypi_provenance.py --pkg uibc-core --version 0.5.9`
is expected to say `2 of 2 file(s) lack provenance`. This is recorded here so that "published" is not
read as "attested". Fixing it needs a PyPI publisher entry (an account action), not a code change.

## 10. Corrigendum carried by this release

The changelog and `README.md` said 0.5.8 was "built and pinned but never uploaded". That was wrong:
PyPI has carried 0.5.8 since 2026-11-27 11:08:34Z (wheel 226,567 B, `sha256:d8897a6b…f1cf`; sdist
4,411,257 B, `sha256:7b9cbc44…527d`, measured 2026-12-23 from the JSON API). The archived 0.5.8 pin
records a GitHub release that was left as a draft; the PyPI upload is a separate fact that paragraph
had lost. Both statements are now in the documents, with the date of measurement.
