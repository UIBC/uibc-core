# resolveRepresentation: the byte stream 7.1 defines

DID Core 7.1 gives two functions, and this build only had one of them:

```
resolve(did, resolutionOptions)            -> « didResolutionMetadata, didDocument, didDocumentMetadata »
resolveRepresentation(did, resolutionOptions) -> « didResolutionMetadata, didDocumentStream, didDocumentMetadata »
```

> "The resolve function returns the DID document in its abstract form (a map). The
> resolveRepresentation function returns a byte stream of the DID Document formatted in
> the corresponding representation."

So a caller that wanted bytes had to serialise the map itself, and nothing in this
repository decided whether those bytes were JSON or JSON-LD — or whether they were
legal at all under 6.3.1.

## What is produced

| `accept` | Result |
|---|---|
| `application/did+json` (default) | stream = the document, `contentType` = `application/did+json` |
| `application/did+ld+json`, document has a valid `@context` | stream = the document, `contentType` = `application/did+ld+json` |
| `application/did+ld+json`, document has no `@context` | `representationNotSupported`, no stream, no `contentType` |
| `application/did+ld+json`, `@context` names another vocabulary first | `representationNotSupported` |
| anything else (`text/html`, …) | `representationNotSupported` |
| `accept` empty, blank, or not a string | `DIDError` (a caller mistake, not a resolution outcome) |

Serialisation is `json.dumps(ensure_ascii=False, separators=(",", ":"))` encoded as
UTF-8: the same map in the order it was built, so the bytes are stable enough to be
receipted. Non-ASCII content survives as UTF-8 rather than as `\u` escapes.

## Why JSON-LD is conditional

6.3.1: "JSON-LD production MUST include the representation-specific `@context` entry.
The serialized value of `@context` MUST be the JSON String `https://www.w3.org/ns/did/v1`,
or a JSON Array where the first item is the JSON String `https://www.w3.org/ns/did/v1`."

A document without that entry is legal as `application/did+json` and is **not** legal
as a JSON-LD stream. Handing one back under `application/did+ld+json` would tell the
consumer it may process it as JSON-LD — which is exactly the class of quiet
over-claiming the gates in this repository exist to prevent. So the media type is
refused, with the reason in `uibcDetail`.

## Why `contentType` is absent on a refusal

7.1: "If resolveRepresentation was called, this structure MUST contain a `contentType`
property containing the Media Type of the representation found in the
didDocumentStream. If the resolution is not successful, this structure MUST contain an
`error` property."

On a refusal there is no stream, so naming a Media Type would describe bytes that do
not exist. `contentType` is set only when a stream is returned, and `error` is set
whenever resolution failed. Both sentences are satisfied without inventing a
`contentType` for an empty stream.

## Shape decisions kept from earlier rounds

- A DID URL carrying a **path** still raises instead of coding: none of the three
  common error values says "you called the wrong function".
- A `#fragment` naming a verification method the document does not declare is
  `notFound`, naming one it does declare resolves.
- A method that hands in document metadata still goes through the 7.1.3 checks — a
  wrong `created` timestamp is refused here for the same reason it is refused in
  `resolve()`.

## Still not done

- `nextUpdate` / `nextVersionId` semantics relative to "the latest version": this build
  has no notion of latest for `did:web`.
- 6.3.2's consumer side — "drop all terms from a DID document that are not defined via
  the `@context`" — still needs a JSON-LD processor this build does not have. The
  JSON-LD stream produced here is the document as authored, with its `@context`
  intact; it is a legal JSON-LD *production*, not an expanded document.
