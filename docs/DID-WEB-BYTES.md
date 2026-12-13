# 200 OK, `text/html`: the document arrived, and it was a web page

What this build checks about the bytes a host sends, and what it did with them before.
Source: W3C DID Core, retrieved 2026-12-13 (`https://www.w3.org/TR/did-core/`),
§6.1, §6.2.1, E.2.

## The rules being applied

> When serializing a DID document, a conforming producer MUST specify a media type of
> `application/did+json` to downstream applications such as described in 7.1.2 DID
> Resolution Metadata.

> All entries of a DID document MUST be included in the root JSON Object.

E.2 defines the JSON-LD serialisation (`application/did+ld+json`). `application/json`
is not what the specification tells a producer to use, and it is what most hosts in
the wild actually send — refusing it would refuse documents that are perfectly
readable. The three are accepted; everything else is refused, and `text/html` above
all.

## What was wrong

`_fetch_json` kept the body and threw the response header away. Two consequences:

- A host answering `200 text/html` — a soft 404, a login wall, a page that rewrites
  unknown paths — reached `json.loads` and came back as **"document is not JSON"**.
  Nothing was wrong with the JSON; there was none, because the host sent a web page.
  The message named the wrong fault, and a caller could not tell it from a genuinely
  malformed document.
- Size and syntax were checked; what the host *claimed* to be sending was not.

## What is judged now

| Input | Verdict |
|---|---|
| `application/did+json` | accepted |
| `application/did+ld+json` | accepted (a JSON serialisation; no `@context` is processed) |
| `application/json` | accepted (what hosts send) |
| any of the above with `; charset=…`, any case, surrounding spaces | accepted |
| `text/html`, `text/plain`, `application/ld+json`, `application/xml`, … | refused, the media type named |
| no `Content-Type` at all | refused: a resolver that cannot tell what arrived must not treat it as a document |
| body over 2 MiB | refused before it is decoded |
| body not bytes | refused |
| body that does not decode as UTF-8 | refused, naming the byte offset |
| body that is not JSON | refused, naming line and column |
| JSON that is not an object (list, string, number, `null`) | refused, citing the root-JSON-Object rule |

The four faults get four different messages, which is the point: "not JSON" covered
three of them with one sentence.

## The live run

`tools/did_web_probe.py --run` fetched five real DIDs on 2026-12-13T08:27:43Z and
wrote `docs/DID-WEB-PROBE.json` and `DID-WEB-PROBE.md`. The receipt records the URL,
HTTP status, the `Content-Type` exactly as received, the byte count, the sha256 of
the body, and this build's verdict.

| DID | HTTP | Content-Type | Verdict |
|---|---|---|---|
| `did:web:identity.foundation` | 200 | `application/json; charset=utf-8` | resolved |
| `did:web:danubetech.com` | 200 | `application/json` | resolved |
| `did:web:www.zhihu.com` | 200 | `text/html; charset=UTF-8` | raised: not a DID document media type |
| `did:web:spruceid.com` | 404 | `text/html; charset=utf-8` | notFound |
| `did:web:w3c-ccg.github.io` | 404 | `text/html; charset=utf-8` | notFound |

The `zhihu` row is the whole reason for this round: 200, six kilobytes, a web page.
Before, that would have been reported as "not JSON".

What the receipt is **not**: it is this operator's measurement from one machine over
the public internet, not a third-party attestation, and it says so in its own
`operator` field. No key, signature, DNS or TLS claim is made, and the receipt never
describes a document as verified or good — only that this build read it the way a
stranger's resolver would have to.

`--check` re-reads the stored receipt offline: every verdict must be one the code
can emit, every expectation must still hold, a digest must be a 64-character sha256
whenever bytes were measured, and a run that *resolved* must have arrived with a
document media type. A recorded `text/html` is allowed only on a refusal — that is
what a refusal looks like.

## What is still not judged

- The keys in either resolved document are not verified: no signature is checked and
  no proof purpose is consulted here.
- No DNS or TLS attestation, no certificate transparency check, and no claim about
  the host's behaviour between runs — only the sha256 lets a reader notice a change.
- `did:web` served with a redirect chain is fetched, but the intermediate hops are
  not recorded in the receipt.
- Documents over the cap never reach the probe, because the transport refuses first.
