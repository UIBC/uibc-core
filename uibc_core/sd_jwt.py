"""SD-JWT selective-disclosure presentation record (G1 / 有证).

Why this exists
---------------
Delegation and credential flows increasingly use SD-JWT / OpenID4VC-style
holder-bound presentations: an issuer issues claims, a holder discloses a
subset, and each disclosure carries a declared digest. The prior code
has signature primitives and DID/PKIX adapters but no selective-disclosure
structure check. This module validates the presentation record offline; it does
not verify the issuer or holder signature, which belongs to the verifier path.

Presentation record:
  * `issuer`  - issuing party;
  * `holder`  - party presenting the disclosure;
  * `issued_at` - issue timestamp;
  * `disclosures` - `{digest, claim, value}`; only disclosed claims are
    asserted; undisclosed claims are not asserted by omission. This module
    checks digest shape/uniqueness only, not that the digest recomputes from
    `value` or the issuer's disclosure;
  * `key_binding` - optional holder-key binding digest when the presentation
    is holder-bound.

Rules: missing issuer/holder/claim -> ``UNKNOWN``; a malformed disclosure
digest, duplicate claim, or duplicate digest -> ``FAIL``.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import is_sha256_hex

__all__ = ["validate_presentation"]


def validate_presentation(record: dict) -> list[Check]:
    checks: list[Check] = []

    for field in ("issuer", "holder"):
        value = record.get(field)
        if not (isinstance(value, str) and value.strip()):
            checks.append(Check("sdjwt:" + field, UNKNOWN, "absent"))
        else:
            checks.append(Check("sdjwt:" + field, PASS, ""))

    disclosures = record.get("disclosures", [])
    if not isinstance(disclosures, list):
        return checks + [Check("sdjwt:disclosures", FAIL, "disclosures must be a list")]

    seen_claims: set[str] = set()
    seen_digests: set[str] = set()
    for i, disc in enumerate(disclosures):
        where = "disclosure[%d]" % i
        if not isinstance(disc, dict):
            checks.append(Check(where, FAIL, "disclosure must be an object"))
            continue
        claim = disc.get("claim")
        if not (isinstance(claim, str) and claim.strip()):
            checks.append(Check(where + ":claim", UNKNOWN, "claim name absent"))
        elif claim in seen_claims:
            checks.append(Check(where + ":claim", FAIL, "duplicate claim " + claim))
        else:
            seen_claims.add(claim)

        digest = disc.get("digest")
        if not is_sha256_hex(digest):
            checks.append(Check(where + ":digest", FAIL, "digest absent or malformed"))
        elif digest in seen_digests:
            checks.append(Check(where + ":digest", FAIL, "duplicate digest"))
        else:
            seen_digests.add(digest)

    key_binding = record.get("key_binding")
    if key_binding is not None:
        if isinstance(key_binding, dict):
            if not is_sha256_hex(key_binding.get("holder_key_digest")):
                checks.append(Check("sdjwt:key_binding", UNKNOWN, "holder key digest absent"))
        else:
            checks.append(Check("sdjwt:key_binding", FAIL, "key_binding must be an object"))
    return checks
