# `alsoKnownAs` is a set of URIs, and a claim — not a proof

What this build reads in the property, what it refuses, and what it deliberately
does not conclude. Source: W3C DID Core, retrieved 2026-12-13
(`https://www.w3.org/TR/did-core/`), §5.1.3, §9.14.

## The rules

> The `alsoKnownAs` property is OPTIONAL. If present, the value MUST be a set where
> each item in the set is a URI conforming to [RFC3986]. This relationship is a
> statement that the subject of this identifier is also identified by one or more
> *other* identifiers.

> Applications might choose to consider two identifiers related by `alsoKnownAs` to
> be equivalent if the `alsoKnownAs` relationship is reciprocated in the reverse
> direction. It is best practice not to consider them equivalent in the absence of
> this inverse relationship. In other words, the presence of an `alsoKnownAs`
> assertion does not prove that this assertion is true.

> §9.14: the `alsoKnownAs` property permits an equivalence assertion to URIs that are
> not governed by the same DID method and cannot be trusted without performing
> verification steps outside of the governing DID method.

Two of those lines cost something. The first is a **set**, not "a string or a set" —
the wording `controller` uses. A bare string here is not a set, and most
implementations accept it anyway. The second is the reciprocal clause: a one-way
claim is the normal case in the wild, and it is exactly the case the specification
tells you not to read as equivalence.

Before this round nothing in `uibc_core.did` read the property at all. Measured:
a document with `alsoKnownAs` set to a bare string, to `["not a uri"]`, to `[1, 2]`,
to a map, or to a list containing its own id passed every check this build had.

## What is judged

| Input | Verdict |
|---|---|
| property absent | `()` — nothing claimed |
| empty set `[]` | `()` — accepted, and asserts nothing (5.1.3 does not say "one or more" here, unlike the verification relationships) |
| `["https://alice.example/"]` | `("https://alice.example/",)` |
| a bare string | refused: "requires a set"; the message names `controller` as the property that *does* allow one string |
| a map, a number, or `None` as the property | refused |
| an item that is not a string (int, `null`, list, map) | refused, naming the type |
| an empty string item | refused |
| a relative reference (`alice.example`) | refused: no scheme, so not a URI |
| a non-ASCII character in an item | refused (a URI percent-encodes those) |
| `%zz`, `%2`, a trailing `%` | refused |
| a percent-encoded path | accepted |
| `mailto:`, `urn:`, `acct:`, any RFC3986 scheme | accepted — 5.1.3 says URI, and 9.14 says these need not be DIDs at all |
| an uppercase scheme (`HTTPS://…`) | accepted |
| the document's own id as an item | refused: the sentence is about *other* identifiers |
| the same item twice | refused: a set does not carry the same item twice |

`alias_reciprocated(first, second)` answers one narrow question — is the claim
mutual? — and returns `forward`, `backward`, `reciprocated`, and both ids. It also
returns `equivalent: None` and a note saying what 5.1.3 says, because two documents
agreeing with each other is still just two documents agreeing: neither side was
authenticated here, and 9.14 says the claim cannot be trusted without checks outside
the method. There is no `equivalent: True` value in this build's vocabulary.

## What is still not judged

- **No verification of the claim.** 5.1.3 asks for "independent verification of an
  `alsoKnownAs` assertion"; nothing here fetches the other identifier or checks that
  it reciprocates against anything but the document you hand it.
- `equivalentId` and `canonicalId` (§9.14) are DID *document metadata*, not document
  properties; this build's resolution metadata stays `{}` (see
  `DID-RESOLUTION-METADATA.md`), so it neither reads nor emits them.
- `resolve_with_metadata()` returns documents without consulting the property: a
  resolved document is not judged on what its aliases are worth. That is a boundary,
  not a gap — resolution says "here is the document", not "this document is true".
