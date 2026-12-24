# External submission on the bench: nti-receipt-byte-form-control

- raised by: control (our reading of an external artefact, not a third party submission)
- arrived: 2026-12-24T09:00:00Z
- layer: evidence
- artefact: lab/fixtures/nti/nti_receipt.json
- question: Does the receipt's published inclusion proof admit exactly one byte form for its declared root?
- where the claim comes from: the receipt carries one inclusion proof and presents it as its canonical proof; no sentence in it admits an alternative byte form. Treating the one published form as the only form is the claim under test - it is ours, not the producer's, which is why this row is marked control
- **this row is a control, not a third party submission**: the claim below is our reading of the artefact, labelled so it cannot be mistaken for their words
- environment: env-ca9410db98e36eab (fingerprint ca9410db98e36eab)
- verdict: **DISAGREEMENT**

## The claim, unedited
```json
{
 "proof_forms_folding_to_root": 1
}
```

## Claim against measurement

| item | claimed | measured | observation | reason code |
|---|---|---|---|---|
| artefact_bytes | (not stated) | e0e385b84e5cace66ec63c55377e18b989e79... | measured_pass | - |
| command_0_exit | (not stated) | 0 | measured_pass | - |
| proof_forms_folding_to_root | 1 | 2 | measured_fail | checked_and_failed |

## What ran
- `D:\Workbuddy\_venv059home\Scripts\python.exe lab/fixtures/nti/independent_verifier.py lab/fixtures/nti/nti_receipt.json` → 0

## What this report does not say

It does not say the submitter is wrong. It says that on env-ca9410db98e36eab, against the bytes at e0e385b84e5cace6, the items above measured differently from the claim. Where a measurement was unavailable the item is `verifier_absent` with a code, not a fail.
