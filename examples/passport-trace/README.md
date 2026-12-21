# Passport trace — read-only example

Run from the repository root:

```bash
python -m uibc_core.cli passport-trace examples/passport-trace --json
```

This case is deliberately **INCONCLUSIVE / exit 3** overall:

| segment | reader | status here | what it means |
|---|---|---|---|
| package | `verify.verify` | `VERIFIED` | Ed25519 seal checks pass, but scope is **unanchored** (key comes from the package) |
| delegation | `delegation_chain.judge_record` | `VERIFIED` | real Ed25519 signature + attenuation over the supplied chain |
| authority_multisig | `authority_multisig.verify_multisig` | `VERIFIED` | 2 distinct authorized Ed25519 keys met threshold 2 over the same signed action+policy; does not prove key holders are independent/honest |
| authority_at_dispatch | `authority_at_dispatch.judge_case` | `STRUCTURAL_ONLY` | record internally consistent with the supplied bytes; evidence signatures/source and side effects are NOT verified |
| action_receipt | `action_receipt.audit_receipt(strict_digest=True)` | `STRUCTURAL_ONLY` | intent/decision/result complete and JCS `payload_digest` matches; NOT signed here and observed outcome is NOT independently verified |
| receipt_chain | `chain.check_chain` | `STRUCTURAL_ONLY` | link hashes recomputed; each envelope signature is NOT verified here |

`required` in `passport-trace.json` lists all six. Because three readers are
structural only, `uibc passport-trace` refuses to call this a full-chain PASS.
That refusal is the point: add only the segments you have actually verified to
`required` to see `PASS`, and never edit the reader status to make it green.

Exit contract: `0 PASS`, `1 FAIL` (a reader found a violation / error),
`3 INCONCLUSIVE`, `2` unreadable manifest. A required segment must be
`VERIFIED`; `STRUCTURAL_ONLY`, `INCONCLUSIVE`, `ABSENT` and undeclared all fail
to satisfy it.
