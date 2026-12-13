# A DID URL with a path was refused whole, so `?service=files` could not be read at all

What this build now reads in the four parts of a DID URL, and what it still refuses.
Source: W3C DID Core, retrieved 2026-12-13 (`https://www.w3.org/TR/did-core/`), §3.2 and
§3.2.1.

## The shape the specification fixes

> The following is the ABNF definition using the syntax in [RFC5234]. It builds on the
> `did` scheme defined in 3.1 DID Syntax. The `path-abempty`, `query`, and `fragment`
> components are defined in [RFC3986]. All DID URLs MUST conform to the DID URL Syntax
> ABNF Rules.

> `did-url = did path-abempty [ "?" query ] [ "#" fragment ]`

> The DID URL syntax supports a simple format for parameters based on the `query`
> component described in Query. Adding a DID parameter to a DID URL means that the
> parameter becomes part of the identifier for a resource.

| Parameter | Value rule (3.2.1) |
|---|---|
| `service` | "Identifies a service from the DID document by service ID. If present, the associated value MUST be an ASCII string." |
| `relativeRef` | "A relative URI reference according to RFC3986 Section 4.2 ... If present, the associated value MUST be an ASCII string and MUST use percent-encoding for certain characters as specified in RFC3986 Section 2.1." |
| `versionId` | "If present, the associated value MUST be an ASCII string." |
| `versionTime` | "MUST be an ASCII string which is a valid XML datetime value ... MUST be normalized to UTC 00:00:00 and without sub-second decimal precision." |
| `hl` | "If present, the associated value MUST be an ASCII string." (non-normative) |

> Support for all DID Parameters is OPTIONAL.

The cost of not reading it: `did:example:123?service=files&relativeRef=/resume.pdf`
is the one form that names a resource *inside* a service, and this build refused it
whole — while `#svc/path`, which is a fragment and not a path, was accepted without
complaint. Measured before this change: any query or path raised `DIDError`, and no
`did_url` symbol existed at all.

## What is judged

| Input | Verdict |
|---|---|
| `did:example:123/path/to/thing` | accepted; `path = "/path/to/thing"`, `segments = ("path", "to", "thing")` |
| `did:example:123?service=files&hl=z` | accepted; parameters in document order |
| `did:example:123/files?service=files#top` | accepted; all four parts kept apart |
| a `//` in the path | refused (an empty segment: `path-abempty` is `*("/" segment)`) |
| a bare `?`, `&&`, or a trailing `&` | refused (names no parameter) |
| `?service` with no `=` | refused (not a name=value pair) |
| `%zz`, `%2`, a trailing `%` | refused (not a percent-encoded octet) |
| a literal non-ASCII byte in the path or a value | refused (a URI is ASCII; percent-encode it) |
| `?service=` empty | refused |
| `?service=https://files.example/` | refused (identifies a service by id, not by address) |
| `?service=did:web:alice.example%23msg` | accepted; `%23` decoded before matching the id |
| `?versionTime=2020-12-20T19:17:47Z` | accepted |
| `?versionTime=2020-12-20T19:17:47.123Z` | refused (sub-second precision) |
| `?versionTime=2020-12-20T19:17:47+00:00` or no `Z` | refused (not normalised to UTC) |
| `?versionTime=2021-02-30T00:00:00Z` or `24:01:00` | refused (no such date or time) |
| `?versionTime=2016-12-31T23:59:60Z`, `24:00:00Z` | accepted (xs:dateTime allows leap seconds and end-of-day) |
| `?relativeRef=https://…` or `//evil.example/x` | refused (not a relative reference) |
| `?relativeRef=` empty | refused |
| `?service=files&service=msg` | **not** refused; `.repeated == ("service",)`, first value kept |
| an unregistered parameter, e.g. `?methodSpecific=ok` | read and returned, value still validated |

`service_for_url(document, url)` resolves `?service=files` against the document's own
`services()`: a bare name, a `#files`, and an absolute `did:...#files` all reach the
same entry; a name the document does not carry is refused *with the ids it does carry*.
`relativeRef` without `service` is refused, because a relative reference has nothing to
be resolved against.

Repeated parameter names are reported rather than refused: DID Core does not forbid
them, and inventing a refusal would be a rule this build made up. Reporting them keeps
the ambiguity visible without pretending the two values agree.

## What is still not judged

- Nothing is dereferenced: the path is parsed, not fetched, and `relativeRef` is not
  appended to the endpoint.
- `versionId` is an ASCII string rule only; no method here has a version registry.
- `hl` is read, not checked against the document (the parameter is non-normative).
- `split_did_url()` still returns only `(did, fragment)`, so it still refuses a path or
  a query — now saying *where* to read them instead of calling them unreadable.
