# DID URL dereferencing (7.2)

DID Core names three functions in 7. This build had `resolve` (round 93 added
`resolveRepresentation`); the third was missing:

```
dereference(didUrl, dereferenceOptions) -> « dereferencingMetadata, contentStream, contentMetadata »
```

What a DID URL dereferences to depends entirely on which part of it is present, and
3.2 says so part by part. This build now answers each part with the rule the spec
gives for it, and refuses where the spec leaves the answer to a DID method.

| DID URL | Result | Ground |
|---|---|---|
| `did:web:a.example` | the DID document, serialised | 7.2 contentStream "MAY be a resource such as a DID document" |
| `…/path` | `notFound`, naming 3.2 Path | "path semantics can be specified by DID Methods" — no method-independent rule exists |
| `…#key-1` | the verification method entry | 3.2 Fragment: "a method-independent reference into a DID document" |
| `…#files` | the service entry | same |
| `…#nothing` | `notFound` | the fragment names no entry of the document |
| `…?service=files` | the endpoint itself, fetched | 3.2.1: `service` selects a service by id |
| `…?service=files&relativeRef=/x` | endpoint + reference, fetched | 3.2.1: `relativeRef` names a resource "at a service endpoint" |
| `…?relativeRef=/x` | `notFound` | a reference needs an endpoint to be resolved against |
| `…?service=ghost` | `notFound` | the document has no such service |

## Error codes: only the two 7.2.2 defines

7.2.2 defines `invalidDidUrl` and `notFound`, and nothing else. So:

- a DID URL that does not parse is `invalidDidUrl` — **not** 7.1.2's `invalidDid`,
  which is a resolution code and belongs to a different result;
- anything that resolves but cannot be dereferenced is `notFound`;
- a Media Type this build cannot produce raises `DIDError`, because no code in 7.2.2
  says "that representation is not available here". Borrowing
  `representationNotSupported` would put a 7.1.2 value into a dereferencing result.

## `contentType`: set where a Media Type exists

7.2.2: "The Media Type of the returned contentStream SHOULD be expressed using this
property if dereferencing is successful." DID Core 6.3 names Media Types for **DID
documents**; it names none for a bare verification method or service entry. Those
therefore come back without a `contentType` rather than with a type this build
invented. External resources carry the type the fetcher reported.

## What the bytes are

- The document case reuses round 93's serialiser and the same conditional JSON-LD
  rule: `application/did+ld+json` only when 6.3.1's `@context` requirement holds.
- A fragment's entry is returned **as authored**, with one change: `id` is made
  absolute. A `#key-1` handed to a caller that never saw this document names nothing,
  and DID Core resolves relative ids against the document id, so the absolute form is
  the same entry read correctly.
- An external resource is fetched by `resource_fetcher(target_url, timeout)` returning
  `(body, content_type)`; text bodies are encoded to UTF-8. Without a fetcher wired the
  answer is `notFound` saying so — not an empty success.

## `relativeRef` follows RFC 3986

Resolved with `urllib.parse.urljoin`, not by string concatenation. Consequence worth
knowing: `relativeRef=/resume.pdf` against `https://a.example/files/` yields
`https://a.example/resume.pdf` (a reference starting with `/` replaces the whole path),
while `../other/x` keeps the base's directory. A DID fragment, if present, travels with
the external target (`?service=agent&relativeRef=/credentials#degree`, Example 6).

## Failure shape

"contentStream ... MUST be empty" and "contentMetadata ... MUST be an empty metadata
structure" on failure: a failed result carries no `contentStream` key at all and an
empty `contentMetadata`, rather than a half-filled triple.

## Still not done

- **Path semantics** stay un-implemented on purpose: they are the method's to define,
  and this build will not invent "take the first service".
- Nothing selects among a service with several endpoints — that is `notFound` with
  the count, not a guess.
- 7.2.1's only registered option is `accept`; `service` / `relativeRef` are read as
  DID URL parameters (3.2.1), which is where the spec puts them.
- Dereferencing still does not authenticate the document it resolved (same gap as
  `resolve`), and external bytes are not size- or type-checked the way DID documents
  are, because they are not DID documents.
