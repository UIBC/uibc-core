# did:web, resolved against documents nobody here controls

Written by `tools/did_web_probe.py --run` on 2026-12-13T08:27:43Z. this build's operator, from this machine, over the public internet; not a third-party attestation.

| DID | HTTP | Content-Type as received | bytes | sha256 (first 16) | transport | resolve | expected |
|---|---|---|---|---|---|---|---|
| `did:web:identity.foundation` | 200 | `application/json; charset=utf-8` | 1367 | `ed807e81aac6a391` | parsed as one JSON object | resolved | resolved |
| `did:web:danubetech.com` | 200 | `application/json` | 2687 | `d39e370e81a358e2` | parsed as one JSON object | resolved | resolved |
| `did:web:www.zhihu.com` | 200 | `text/html; charset=UTF-8` | 6011 | `18e60dad0803d9a9` | refused: document at https://www.zhihu.com/.well-known/did.j | raised | raised |
| `did:web:spruceid.com` | 404 | `text/html; charset=utf-8` | 10 | `493fda53120050f8` | http 404: the host answered with a body, and not with a DID  | notFound | notFound |
| `did:web:w3c-ccg.github.io` | 404 | `text/html; charset=utf-8` | 9115 | `70d613e3acfba24f` | http 404: the host answered with a body, and not with a DID  | notFound | notFound |

The sha256 is over the bytes as received, so a reader can tell whether the
document changed since this run without keeping a copy of it. What is not
here: any check of the keys' signatures, any DNS or TLS attestation, and any
claim that these documents are *good* — only that this build read them the
same way a stranger's resolver would have to.
