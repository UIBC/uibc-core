# `equivalentId` / `canonicalId`: a method's own claim, and the one rule that makes it stronger

Both properties live in **DID document metadata**, not in the document. This build
carried `didDocumentMetadata: {}` and read nothing at all, which was honest for a
did:web resolver but meant any method handing metadata in got it passed through
untouched. Source: W3C DID Core, retrieved 2026-12-13, §7.1.3 and §9.14.

## The rules, verbatim

> `equivalentId` … If present, the value MUST be a set where each item is a string
> that conforms to the rules in Section 3.1 DID Syntax. … Each `equivalentId` DID
> value MUST be produced by, and a form of, the same DID method as the `id` property
> value. (e.g., `did:example:abc == did:example:ABC`)

> `canonicalId` … identical to the `equivalentId` property except: a) it is
> associated with a single value rather than a set, and b) the DID is defined to be
> the canonical ID for the DID subject within the scope of the containing DID document.
> … The value MUST be a string that conforms to the rules in Section 3.1 DID Syntax.

> §9.14: `equivalentId` "is a much stronger form of equivalence than `alsoKnownAs`
> because the equivalence MUST be guaranteed by the governing DID method".

## What is judged

| Metadata | Verdict |
|---|---|
| key absent | `()` / `None` — both properties are MAY |
| `equivalentId` a set of same-method DIDs | accepted, order kept |
| `equivalentId` a bare string | refused: a set is required, and a single value is `canonicalId`'s shape |
| `equivalentId` a map, or an entry that is not a string | refused |
| an entry that is not a DID (`alice.example`, `did:`, `https://…`) | refused by the §3.1 parser |
| an entry from **another method** (`did:plc:abc` under `did:web`) | refused, and the message names `alsoKnownAs`/§9.14 as the property for cross-method claims |
| the same entry twice | refused: a set does not carry the same item twice |
| `canonicalId` a single same-method string | accepted |
| `canonicalId` a set | refused, pointing at `equivalentId` |
| `canonicalId` from another method | refused |
| unknown keys (`created`, method extensions) | not judged: 7.3 keeps the registry open |

One thing deliberately **not** required: `canonicalId` appearing inside `equivalentId`.
7.1.3 does not say so, and inventing it would refuse metadata that is legal as written.

## Wiring

`DIDResolutionResult(..., did_document_metadata=…)` now runs
`document_metadata_problem()` over what a method hands in and refuses the two keys it
can judge when they are wrong, instead of passing them through. `did:web` still
returns `{}` from `resolve_with_metadata()` — it has no registry, so it defines no
alternative forms, and empty is the honest answer.

## What is still not done

- `created` / `updated` / `deactivated` / `nextUpdate` / `versionId` / `nextVersionId`
  are not judged: they are about a log this build does not keep for did:web, and for
  PLC they belong to the clock work that is still open (`nullified`, 72-hour windows).
- The guarantee itself is the method's: this build checks the shape and the
  same-method rule, not that a method actually guarantees equivalence.
