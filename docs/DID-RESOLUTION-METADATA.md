# A failed resolution used to be a sentence, not a keyword

What this build now reports when resolution fails, and what it refuses to report.
Source: W3C DID Core, retrieved 2026-12-13 (`https://www.w3.org/TR/did-core/`),
§7.1, §7.1.2, §7.1.3.

## The contract the specification fixes

> The `error` code from the resolution process. This property is REQUIRED when there
> is an error in the resolution process. The value of this property MUST be a single
> keyword ASCII string.

> `invalidDid` — The DID supplied to the DID resolution function does not conform to
> valid syntax. `notFound` — The DID resolver was unable to find the DID document
> resulting from this resolution request. `representationNotSupported` — returned if
> the representation requested via the `accept` input metadata property is not
> supported by the DID method and/or DID resolver implementation.

> `contentType` — REQUIRED if resolution is successful and if the `resolveRepresentation`
> function was called. This property MUST NOT be present if the `resolve` function was
> called.

> `created` — DID document metadata SHOULD include a `created` property ...

Before this round a failure was a `DIDError` carrying a prose sentence: a caller could
read it, a program could not branch on it, and there was no
`{didDocument, didResolutionMetadata, didDocumentMetadata}` at all.

## What is judged

| Input | Result |
|---|---|
| valid DID, document obtained | `didDocument` + two metadata objects; `ok` true |
| `contentType` in the resolution metadata | **never** — this is `resolve`, not `resolveRepresentation` |
| `didDocumentMetadata` | `{}`: no rule here knows a creation time, and an empty object says "nothing recorded" while a timestamp would say something false |
| malformed DID string (`did:example`, `""`, `did:Example:123`, `did:key:`, trailing `#`, a space in the id) | `error = invalidDid` |
| method with no published rule (`did:ion:…`) | `error = notFound` |
| transport failure (DNS/TLS/`URLError`, HTTP 404) | `error = notFound`, with the reason under `uibcDetail` |
| fragment the document does not declare | `error = notFound`, naming what it does declare |
| `accept: application/did+ld+json` | `error = representationNotSupported` (nothing here processes a `@context`) |
| `accept: application/json` | `error = representationNotSupported` |
| `accept: application/did+json`, any case, with `; charset=…` | accepted |
| `accept` that is not a string, or blank | **raised**, not coded: there is no Media Type to refuse |

An error result omits `didDocument` rather than setting it to `null`, so a caller
cannot mistake a placeholder for a document.

## Deliberately raised, not mislabelled

Two cases have no common error value, and borrowing one would be a false statement:

- **A DID URL with a path.** `did:web:alice.example/files` is valid syntax and the
  wrong function — 7.2 dereferences a path, 7.1 resolves a DID. `invalidDid` would
  blame a well-formed identifier.
- **A document that was found and then failed its checks** (wrong `id`, not an
  object, not JSON, over the size cap). `notFound` would deny it was retrieved;
  `invalidDid` would blame the DID string, which is not what went wrong.

Both raise `DIDError` with the reason, and neither is reported as a code.

`uibcDetail` holds the explanation on a coded failure. It is not a DID Core property,
and the name is this build's, so no consumer mistakes it for a registered value.

`resolve()` keeps its old contract — a document, or an exception — because every
existing caller depends on it; `resolve_with_metadata()` is the new entry point for
callers that need the code.

## What is still not judged

- `represent a DID document` for `resolveRepresentation`: no byte stream, no
  `contentType` value is ever produced, so that function is unimplemented rather
  than faked.
- `didDocumentMetadata` properties other than emptiness: `created`, `updated`,
  `deactivated`, `nextUpdate`, `equivalentId`, `canonicalId` are all unknown here —
  `did:key` has no timestamps and no method here tracks a version history.
- The registry's wider error set (e.g. method-not-supported) is not borrowed: only
  the three values the specification text defines are emitted.
