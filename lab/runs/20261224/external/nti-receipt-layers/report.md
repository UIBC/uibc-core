# External submission on the bench: nti-receipt-layers

- raised by: Abisheak P <abisheakp197@gmail.com>
- arrived: 2026-12-23T16:04:06Z
- layer: evidence
- artefact: lab/fixtures/nti/nti_receipt.json
- question: Can a third party reach a verdict on the lost-response receipt from the receipt's own declared encodings, without running the producer's verifier?
- where the claim comes from: the receipt is published as a conformance artefact at commit 1ebd198 and its own verify_receipt.py exits 0 on it; the claim above is only that a verifier outside the producer's code can reproduce the receipt's declared values and exit 0
- environment: env-ca9410db98e36eab (fingerprint ca9410db98e36eab)
- verdict: **AGREEMENT**

## The claim, unedited
```json
{
 "artefact_sha256": "e0e385b84e5cace66ec63c55377e18b989e79cddc850ab168cc017072a2b5aef",
 "exit": {
  "all": 0
 }
}
```

## Claim against measurement

| item | claimed | measured | observation | reason code |
|---|---|---|---|---|
| artefact_bytes | e0e385b84e5cace66ec63c55377e18b989e79... | e0e385b84e5cace66ec63c55377e18b989e79... | measured_pass | - |
| command_0_exit | 0 | 0 | measured_pass | - |

## What ran
- `D:\Workbuddy\_venv059home\Scripts\python.exe lab/fixtures/nti/independent_verifier.py lab/fixtures/nti/nti_receipt.json` → 0

## What this report does not say

It does not say the submitter is wrong. It says that on env-ca9410db98e36eab, against the bytes at e0e385b84e5cace6, the items above measured differently from the claim. Where a measurement was unavailable the item is `verifier_absent` with a code, not a fail.
