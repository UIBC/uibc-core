# Gap-p0 modules — merged into main, NOT YET INTEGRATED

Status (updated 2026-12-20): the 25 new modules and their 25 test modules **are in main** as of `ea14f449` / PR #981 (current main at audit time `7fae71e4`). They are **not wired end-to-end**: only `repro_anchor` is imported by another module of this batch; the other 24 have no caller outside their own tests and no `tools/` or `verify` entry point. "Merged" is not "integrated", and unit tests written alongside a module are not independent validation. Do not describe these as shipped production capabilities; most are `STRUCTURAL_ONLY` (check their module docstrings: they explicitly do not verify signatures or query external state).

Original offline preparation (2026-12-18) remains the provenance: source `D:\Workbuddy\uibc-core-gap-p0-20261218` (no git), with `ADMISSION=REFUSE`, `can_stake_new=False`, `fully=0`.

## What is in this branch

- **P0:** `evidence_method`, `repro_anchor`, `coverage_reconcile`, `statement_identity`, `delegation_propagation`.
- **P1:** `rats_admission`, `memory_bundle`, `threat_catalogue`, `sponsor_bond`, `statement_vector`.
- **P2:** `sd_jwt`, `revocation_signal`, `workload_identity`, `standard_mapping`.
- **C1–C11:** `auth_type`, `session_bound`, `memory_governance`, `execution_chain`, `supply_provenance`, `action_receipt`, `verifier_evaluation`, `cascade_revocation`, `boundary_constraints`, `authority_lifecycle`, `evidence_chain`.
- `release_gate.py`, `__init__.py` and `tests/conftest.py` already exist on main; the identical existing files were not overwritten.
- Source: `D:\Workbuddy\uibc-core-gap-p0-20261218` (no git). `README.md` there called it an offline draft, with `ADMISSION=REFUSE`, `can_stake_new=False`, `fully=0`.

## Checks on this branch

- New 25 test modules: **160 passed in 3.04s** on Windows/Python 3.13.15 against merged main `338b0998` plus these changes. Same-operator local run; not external validation.
- Main's own CI is not run for this branch yet.

## Known items before this can be considered for main

- Source review of all 25 modules has not been done by an independent reviewer.
- `repro_anchor` should use `canonical.hash_obj` (RFC 8785 JCS) for compact JSON digests before integration.
- `revocation_signal` still needs a real signal endpoint for an end-to-end rerun.
- Repo policy / owner confirmation / AITB strict seal conditions stated in the source README are not satisfied.
- Do not call these capabilities shipped, adopted or externally verified.
