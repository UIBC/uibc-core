"""SPIFFE/SVID workload-identity adapter (G3 / 有籍).

Why this exists
---------------
Workload identity systems such as SPIFFE/SPIRE carry an SVID whose identity
is a `spiffe://trust-domain/path` URI. The prior identity adapter covers
DID and PKIX; this module adds the SPIFFE shape as a same-interface adapter
so the judgement layer does not special-case the scheme.

Adapter verdicts mirror `identity_adapter`:
  * `UNSUPPORTED` - scheme is not SPIFFE;
  * `INVALID`     - SPIFFE scheme but the id is malformed under its grammar;
  * `INCONCLUSIVE` - well-formed, but surrounding trust was not evaluated
    (no anchor, no registry check) -- resolving an id is not a standing claim.

This module parses and classifies only. It does not fetch an SVID bundle or
verify a signature.
"""

from __future__ import annotations

__all__ = ["parse_svid", "classify_svid"]

# Seven-state vocabulary, mirroring interop_result.STATES.
UNSUPPORTED = "UNSUPPORTED"
INVALID = "INVALID"
INCONCLUSIVE = "INCONCLUSIVE"

_SCHEME = "spiffe://"


def parse_svid(spiffe_id: str) -> dict | None:
    """Parse a SPIFFE URI into `{trust_domain, path}`; None if malformed."""
    if not isinstance(spiffe_id, str) or not spiffe_id.startswith(_SCHEME):
        return None
    rest = spiffe_id[len(_SCHEME):]
    if not rest or rest.endswith("/") or " " in rest:
        return None
    parts = rest.split("/")
    trust_domain = parts[0]
    if not trust_domain or any(not seg for seg in parts):
        return None
    path = "/" + "/".join(parts[1:]) if len(parts) > 1 else ""
    return {"trust_domain": trust_domain, "path": path}


def classify_svid(spiffe_id: str) -> tuple[str, dict]:
    """Return an adapter verdict and the parsed record (empty on UNSUPPORTED/INVALID)."""
    if not isinstance(spiffe_id, str) or not spiffe_id.startswith(_SCHEME):
        return UNSUPPORTED, {}
    parsed = parse_svid(spiffe_id)
    if parsed is None:
        return INVALID, {}
    record = {"scheme": "spiffe", "subject": spiffe_id, **parsed}
    return INCONCLUSIVE, record
