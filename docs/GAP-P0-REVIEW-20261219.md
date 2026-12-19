# Gap-p0 modules — review branch, not merged

Status: **draft / self-run only**. 25 new modules from the 2026-12-18 offline gap-p0 preparation plus their 25 test modules. Imported onto `feat/gap-p0-review-20261219` from main `338b0998`; they have not been accepted into main and are not part of the v0.5.8 baseline.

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
