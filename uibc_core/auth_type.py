"""Authorization-type attestation claim (C1 / 授权类型声明).

Why this exists
---------------
Session-layer attestations such as the ATA draft (draft-anokhin-ata) carry a
*type* claim: is the connected party a human credential or an AI provider
instance? The claim composes with existing transports and protocols (TLS,
QUIC, MLS, MCP, A2A) and deliberately does NOT replace mTLS / SPIFFE /
OAuth2.1 / FIDO2. It also must NOT, by itself, assert who authored the content
or how the model behaved -- type is an identity-classification claim, not a
content-attribution verdict.

This module validates the claim record locally. It parses and classifies only;
it does not verify a signature, resolve a key, or fetch an attestation.

Checks are again PASS / FAIL / UNKNOWN:
  * absent required field -> UNKNOWN (evidence missing, not permission);
  * an out-of-vocabulary token or an over-reaching scope -> FAIL;
  * a well-formed, in-scope claim -> PASS (trust still unevaluated elsewhere).
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = [
    "AI_INSTANCE",
    "CHANNELS",
    "HUMAN",
    "TYPES",
    "auth_type_report",
    "validate_claim",
]

HUMAN = "human"
AI_INSTANCE = "ai-instance"
TYPES = (HUMAN, AI_INSTANCE)

# Transports / protocols the type claim is known to compose with.
CHANNELS = ("tls", "quic", "mls", "mcp", "a2a")


def validate_claim(claim: dict) -> list[Check]:
    """Validate an authorization-type attestation record."""
    checks: list[Check] = []

    if not isinstance(claim, dict):
        return [Check("claim:record", UNKNOWN, "claim is not a record")]

    # Type classification.
    ctype = claim.get("type")
    if ctype is None:
        checks.append(Check("claim:type", UNKNOWN, "type claim absent"))
    elif ctype not in TYPES:
        checks.append(Check("claim:type", FAIL,
                            "unknown type %r; expected one of %s" % (ctype, TYPES)))
    else:
        checks.append(Check("claim:type", PASS, ""))

    # Subject the type claim is bound to.
    subject = claim.get("subject")
    if not subject:
        checks.append(Check("claim:subject", UNKNOWN, "subject not named"))
    else:
        checks.append(Check("claim:subject", PASS, ""))

    # Composition channels.
    channels = claim.get("channels")
    if channels is None:
        checks.append(Check("claim:channels", UNKNOWN, "channels absent"))
    elif not isinstance(channels, list) or not channels:
        checks.append(Check("claim:channels", FAIL, "channels must be a non-empty list"))
    else:
        unknown = [ch for ch in channels if ch not in CHANNELS]
        if unknown:
            checks.append(Check("claim:channels", FAIL,
                                "unknown composition channels: %r" % (unknown,)))
        else:
            checks.append(Check("claim:channels", PASS, ""))

    # Scope guard: a type claim must not assert content authorship or model
    # behavior. An explicit over-reach flag is a FAIL; an absent flag is not
    # promoted to a PASS here.
    content_claim = claim.get("asserts_content_author")
    behavior_claim = claim.get("asserts_model_behavior")
    if content_claim:
        checks.append(Check("claim:scope", FAIL,
                            "type attestation must not assert content authorship"))
    elif behavior_claim:
        checks.append(Check("claim:scope", FAIL,
                            "type attestation must not assert model behavior"))
    elif content_claim is False and behavior_claim is False:
        checks.append(Check("claim:scope", PASS, "both overreach flags explicitly false"))
    else:
        checks.append(Check("claim:scope", UNKNOWN, "scope guard not declared"))

    return checks


def auth_type_report(claim: dict) -> dict:
    """Plain-data report: classification, subject, channels, over-reach flag."""
    if not isinstance(claim, dict):
        return {"type": None, "subject": None, "channels": [], "overreach": None}
    return {
        "type": claim.get("type"),
        "subject": claim.get("subject"),
        "channels": claim.get("channels") if isinstance(claim.get("channels"), list) else [],
        "overreach": bool(claim.get("asserts_content_author") or claim.get("asserts_model_behavior")),
    }
