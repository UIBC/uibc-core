# A key another DID controls is that DID's key

What this build reads, and refuses to read, in `verificationMethod.controller` and the
document's own `controller`. Source: W3C DID Core, retrieved 2026-12-13
(`https://www.w3.org/TR/did-core/`).

## The two properties are not the same thing

The document's `controller` (DID Core §5.1.2) is "OPTIONAL. If present, the value MUST
be a string or a set of strings that conform to the rules in 3.1 DID Syntax." It names
the DIDs that may make changes to this document.

`verificationMethod.controller` (§5.2.1) is a different property with the same spelling:
"the value of `controller` for a verification method is not necessarily a DID controller."
And the specification is explicit that the property is required on every method:

> The verification method map MUST include the `id`, `type`, `controller`, and specific
> verification material properties ...

> Since a key can't control itself, and the key controller cannot be inferred from the
> DID document, it is necessary to explicitly express the identity of the controller of
> the key.

So "no controller on the method" is not shorthand for "the subject controls it". This
build refuses it and names the method, rather than inventing an owner the document did
not write.

## Why a foreign controller is refused when selecting a key

Not because another DID may not hold a key — it may — but because that key would not
speak for *this* subject:

> Note that the verification method indicated by the `authentication` property of a DID
> document can only be used to authenticate the DID subject. To authenticate a different
> DID controller, the entity associated with the value of `controller` ... needs to
> authenticate with its own DID document and associated authentication verification
> relationship.

Measured before this change: a document whose only authentication key declared
`controller: did:web:evil.example` was accepted, the key came back, and a signature
made with it verified against `did:example:alice`. That is this build performing a
delegation nobody declared.

After the change the same document is refused by name — both the owner and the subject
appear in the message — unless the document itself lists that DID under its own
`controller` property, which is the one place a delegation can be written down.

## What is judged

| Input | Verdict |
|---|---|
| method `controller` equals the document `id` | accepted (the normal case) |
| method `controller` equals one of the document's `controller` entries | accepted — a declared delegate |
| method `controller` is another DID | refused, message names both |
| method has no `controller` at all | refused, message names the method |
| method `controller` is a DID URL with a fragment (`did:x#k`) | refused: that names a key, not a subject |
| document `controller` is a bare name (`alice.example`) | refused |
| document `controller` entry is not a string | refused |
| document `controller` absent / empty array | `[]` — "nobody else said" is not "others refused" |
| caller passes `allow_foreign_controller=True` | key returned, ownership not enforced (the caller has its own reason) |

## What is not judged

- Whether the foreign controller's own document actually grants that method. This build
  does not fetch a second document to check a delegation; it only reads what the
  document in hand declares.
- Whether a declared delegate is *authorised* to hold that key. `controller` on the
  document is the delegation; who authorised the delegate is the method's business.
- Case and normalisation of DID strings. Comparison is exact, because DID methods define
  their own case rules and did:web hosts are the one place case could be folded.
- `alsoKnownAs` (§5.1.3) is read as URIs only, and is not consulted here.
- Keys referenced from another document (§5.2.2 allows a method id that is not in this
  document) remain out of scope; the ownership rule only fires on methods this document
  carries.
