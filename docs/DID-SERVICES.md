# Two services under one name is a question the reader cannot answer

What this build reads in `service`, and what it refuses. Source: W3C DID Core,
retrieved 2026-12-13 (`https://www.w3.org/TR/did-core/`).

## The shape the specification fixes

> `service` — The service property is OPTIONAL. If present, the associated value MUST be
> a set of services, where each service is described by a map. Each service map MUST
> contain `id`, `type`, and `serviceEndpoint`.

> `id` — The value of the `id` property MUST be a URI conforming to [RFC3986]. A
> conforming producer MUST NOT produce multiple service entries with the same id. A
> conforming consumer MUST produce an error if it detects multiple service entries with
> the same id.

> `type` — The value of the `type` property MUST be a string or a set of strings.

> `serviceEndpoint` — a string that conforms to the rules of [RFC3986] for URIs, a map,
> or a set composed of a one or more strings that conform to the rules of [RFC3986] for
> URIs and/or maps.

The duplicate rule is the one that costs something. Two entries under `#msg`, one
pointing at `https://msg.example/` and one at `https://evil.example/`, are not a
formatting mistake: whichever entry a reader picks, the other is a lie the document
itself published. Measured before this change: such a document resolved without a word,
because nothing in this build read `service` at all.

## What is judged

| Input | Verdict |
|---|---|
| duplicate id, after resolving `#msg` against the document id | refused, both endpoints named |
| relative id `#msg` | accepted, resolved to `did:...#msg` |
| absolute id | accepted as written |
| `service` given as one map instead of a set | refused, with the reason (one map cannot be told from a malformed entry) |
| entry missing `id` / `type` / `serviceEndpoint` | refused, field named |
| `type` as a string | accepted, returned as a one-element set |
| `type` as an empty set or holding a non-string | refused |
| `serviceEndpoint` as a URI | accepted |
| `serviceEndpoint` with no scheme (`msg.example/inbox`) | refused: that is a relative reference, not a URI |
| `serviceEndpoint` as a map | accepted, returned as a one-element list |
| `serviceEndpoint` as a set of URIs and/or maps | accepted, flattened in document order |
| `serviceEndpoint` as an empty set | refused |
| no `service` property | `[]` — advertises nothing is not advertises something broken |

## What is not judged

- Whether the endpoint actually answers. This build reads the document; it does not
  dial the service.
- Whether the service type is registered in the DID Specification Registries. A type
  outside the registry is read, not refused; the specification says SHOULD.
- Whether two entries with *different* ids point at the same endpoint, which is legal
  and sometimes intended (a service offered under two names).
- The `service` property is not consulted by `resolve()`: a document with duplicate
  service ids still resolves, and the error is produced when a caller asks for the
  services. That split is deliberate — resolution and "what does this document
  advertise" are different questions — but it means a caller that never calls
  `services()` never sees the duplicate.
