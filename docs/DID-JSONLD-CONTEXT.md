# `@context` under `application/did+ld+json`: the rule this build used to skip

`DOCUMENT_CONTENT_TYPES` has always accepted `application/did+ld+json`, because a
did:web host is free to answer with it. Nothing looked at the entry afterwards. So
a document served as JSON-LD with **no `@context` at all**, or with a layered array
whose **first item was some other vocabulary**, parsed cleanly and resolved as if
the W3C terms applied. Source: W3C DID Core, retrieved 2026-12-13, §6.3.1 and §6.3.2.

## The rule, verbatim

> JSON-LD production MUST include the representation-specific `@context` entry. The
> serialized value of `@context` MUST be the JSON String
> `https://www.w3.org/ns/did/v1`, or a JSON Array where the first item is the JSON
> String `https://www.w3.org/ns/did/v1` and the subsequent items are serialized
> according to the JSON representation production rules.

## What is judged — and only when the media type asks for it

| Media type | `@context` verdict |
|---|---|
| `application/did+ld+json` | `jsonld_context_problem()` runs; any fault refuses the document |
| `application/did+json`, `application/json` | not judged — 6.2 JSON does not require the entry |

| `@context` value | Verdict under LD |
|---|---|
| absent | refused: 6.3.1 makes the entry mandatory |
| the single string `https://www.w3.org/ns/did/v1` | accepted — Examples 22 and 24 use exactly this |
| `[v1, "https://…/v1", …]` | accepted |
| `["https://example.org/other/v1", v1]` | refused: the first item is another vocabulary, so the document is not claiming what a reader would apply |
| `[]` | refused: no first item |
| another single string | refused |
| a map, `null`, a number | refused |
| `[v1, {"b": 1}]` | accepted — 6.3.1 restricts the first item only, and inventing a rule for the rest would refuse layered contexts the spec shows as valid |

Two non-rules were measured before being written down, because both are the kind of
thing that gets "fixed" into a false refusal:

- **a single string is legal here.** `alsoKnownAs` (§5.1.3) is set-only; `@context` is
  not. The two properties are next to each other in the document and not
  interchangeable.
- **plain `application/did+json` needs no `@context`.** The same bytes are a JSON
  representation there. Requiring the entry would refuse documents the spec accepts.

`did_web_response()` now carries `context_problem` — filled only for the LD media type,
`None` meaning "not asked", and never raising, because a probe records bytes it may
have refused.

## What is still not done

6.3.2: conforming consumers that process a JSON-LD representation **SHOULD drop all
terms from a DID document that are not defined via the `@context`**. That needs a JSON-LD
processor; this build has none. So `application/did+ld+json` is still **not** a representation
this build *returns* (`RESOLVE_REPRESENTATIONS` unchanged) — the round makes it a representation
it can refuse to *misread*, not one it can produce. Claiming the output side would
promise expansion this build cannot perform.
