# A deactivated `did:webvh`: read, kept, obeyed

The method specification states the `deactivated` rule three times, once for each
place it matters — the log, the resolver's output, and the resolver's answer for a
prior version. All three were unimplemented: `parameters.deactivated` was merged
into the parameter set and then never looked at again. A log that said
`"deactivated": true` resolved exactly like a live one, and `did:webvh` was the only
versioned method in this build whose retirement a caller could not detect.

## What the specification says

From `did:webvh` v1.0 (DID WebVH Trusted Resolution), §"Deactivation":

> To deactivate a did:webvh DID per the [DID-CORE] specification, the DID
> Controller MUST add to the DID log entry parameters the property name and value
> `"deactivated": true`. Once done, a resolver MUST NOT return the DIDDoc and MUST
> include `"deactivated": true` in the DID Resolution Metadata.

> To resolve a prior version of a deactivated did:webvh DID, a client can use the
> appropriate DID Resolution query parameters `versionId`, `versionTime`, …
> **When such a DID is resolved in this way, the DID Resolution Metadata MUST
> include the property name and value `"deactivated": true`.**

And the entry in the parameter table:

> `deactivated`: A JSON boolean that indicates whether the DID has been deactivated.
> A deactivated DID is no longer subject to updates but remains resolvable.
> Defaults to false if not set in the first DID log entry. **If set to true, the DID
> is considered deactivated and no further updates to the DID are permitted.**

The type is part of the rule, not decoration: the specification elsewhere forbids
`null` for parameter values because it "removes the typing information". So a
`"deactivated": "true"` string is refused rather than read as truthy.

## What this build does now

| Question | Answer |
| --- | --- |
| Does a log entry after a deactivated one verify? | No — `WebVHError`, "no longer subject to updates" |
| Is `deactivated` typed? | Yes — anything but a JSON boolean is refused |
| Is the flag kept per version? | Yes — `history[i]["deactivated"]` |
| Is the flag reported? | Yes — `verify_log(...)["deactivated"]` |
| `resolve()` of a deactivated DID | Raises `DIDError`: no DIDDoc may be returned |
| `resolve_with_metadata()` of a deactivated DID | `did_document=None`, metadata `{"deactivated": true}`, **no** `error` key |
| `resolve_with_metadata(?versionId=<prior version>)` | Document returned; metadata `{"versionId": …, "deactivated": true}` |
| `resolve_with_metadata(?versionId=<deactivated version>)` | `did_document=None`; metadata `{"versionId": …, "deactivated": true}` |
| `resolve_representation()` | `notFound`, with the reason spelled out — not a stream of a document that must not be returned |
| `dereference()` | `notFound`, same reason |

The two flags are kept apart on purpose. "This version is deactivated" and "this DID
is deactivated" are different questions: a prior version's document is still the
answer to "what did version 1 say", and the specification explicitly allows that
request — it only demands the flag in the metadata. The deactivated version's own
document, and the current document of a deactivated DID, may not be returned at all.

## Why `resolve()` raises instead of returning nothing

DID Core's `resolve()` returns a document or an error, and `did:webvh` says a
resolver MUST NOT return the DIDDoc. Returning `None` would be a fourth outcome the
resolution contract does not have; raising `DIDError` is the outcome it does have.
`resolve_with_metadata()` is where the specification's own answer fits — no document,
no error, `deactivated: true` in the metadata — so a caller who needs "found, and
retired" asks there.

`resolve_representation()` and `dereference()` have no such slot: both answer with
bytes taken from a document. With no document that may be returned there are no
bytes, and `notFound` with the reason is the honest answer rather than a stream that
contradicts the method specification.

## The identity adapter says "deactivated", not "INVALID"

The adapter's `VERIFIED` state is a statement about evidence: the log's signatures,
the chain, the witness threshold. A deactivated DID's log is none of those things
worse. So the state stays `VERIFIED` and the note gains "the DID is deactivated, so
per the method specification no DIDDoc is returned" — a retirement reported as a
retirement, not as a broken record.

## What this round measured

Before: 11 of 11 new tests fail (nothing read the flag at all). After: 11 of 11 pass,
and the 151 existing `did:*`/`plc` tests still pass. None of the new tests were
green before the change, so the suite has no test that was passing for the wrong
reason.
