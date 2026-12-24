"""SCITT statement identity, cross-statement references, derived subject (G4 / U6, U3).

Why this exists
---------------
SCITT common-layer work names statements, references other statements, and
derives the subject a statement pertains to. The prior COSE reader/writer
handled a tagged COSE_Sign1 with CWT claims, an observer position and a
RFC 9942 receipt, but did not bind a statement identifier, cross-reference
list, or derived subject. This module validates those three axes offline.

Axes:
  * `statement_id`  - stable identifier for this signed statement;
  * `cross_refs`    - references to other statements/receipts/artifacts/
    policies; each `{kind, ref}`;
  * `derived_subject` - `None`, or `{subject_type, id}` for the subject the
    statement pertains to, derived from protected header claims;
  * `payload_digest` - declared sha256 digest of the statement payload. This
    module checks its 64-hex shape only; it does not receive the payload bytes,
    so it cannot prove the digest binds the payload. That recomputation belongs
    to the caller/verifier path.

Structural discipline (mirrors the statement-identification draft): a bare
COSE_Sign1 that reads structurally is NOT automatically a conformant SCITT
statement. Without a recognized profile tag the envelope is reported
``UNKNOWN`` ("readable, profile not confirmed"), not a pass.

No network resolution is performed here; cross-reference format is checked,
reachableity is an audit-path concern.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check
from .repro_anchor import is_sha256_hex

__all__ = [
    "REF_KINDS",
    "validate_statement",
    "derive_subject",
    "profile_status",
]

REF_KINDS = ("statement", "receipt", "artifact", "policy", "endpoint")
RECOGNIZED_PROFILES = ("scitt-common-layer/0.1",)


def _cross_ref_checks(refs: list) -> list[Check]:
    checks: list[Check] = []
    if not isinstance(refs, list):
        return [Check("cross_refs:shape", FAIL, "cross_refs must be a list")]
    for i, ref in enumerate(refs):
        where = "cross_refs[%d]" % i
        if not isinstance(ref, dict):
            checks.append(Check("cross_refs:" + where, FAIL, "entry must be an object"))
            continue
        kind = ref.get("kind")
        target = ref.get("ref")
        if kind not in REF_KINDS:
            checks.append(Check("cross_refs:" + where + ":kind", FAIL,
                                "unknown kind %r" % (kind,)))
        if target is None or (isinstance(target, str) and not target.strip()):
            checks.append(Check("cross_refs:" + where + ":ref", UNKNOWN, "reference absent"))
        elif not isinstance(target, str):
            checks.append(Check("cross_refs:" + where + ":ref", FAIL, "reference must be a string"))
        if kind in REF_KINDS and isinstance(target, str) and target.strip():
            checks.append(Check("cross_refs:" + where, PASS, ""))
    return checks


def _subject_checks(subject: object) -> list[Check]:
    if subject is None:
        return [Check("derived_subject:present", UNKNOWN, "no derived subject declared")]
    if not isinstance(subject, dict):
        return [Check("derived_subject:shape", FAIL, "derived_subject must be an object or null")]
    checks: list[Check] = []
    for field in ("subject_type", "id"):
        value = subject.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            checks.append(Check("derived_subject:" + field, UNKNOWN, "absent"))
        elif not isinstance(value, str):
            checks.append(Check("derived_subject:" + field, FAIL, "must be a non-empty string"))
        else:
            checks.append(Check("derived_subject:" + field, PASS, ""))
    return checks


def validate_statement(doc: dict) -> list[Check]:
    """Validate a statement document's identity, refs and subject."""
    checks: list[Check] = []

    sid = doc.get("statement_id")
    if sid is None or (isinstance(sid, str) and not sid.strip()):
        checks.append(Check("statement:id", UNKNOWN, "statement_id absent"))
    elif not isinstance(sid, str):
        checks.append(Check("statement:id", FAIL, "statement_id must be a string"))
    else:
        checks.append(Check("statement:id", PASS, ""))

    digest = doc.get("payload_digest")
    if digest is None or (isinstance(digest, str) and not digest.strip()):
        checks.append(Check("statement:payload_digest", UNKNOWN, "absent"))
    elif not is_sha256_hex(digest):
        checks.append(Check("statement:payload_digest", FAIL, "not a sha256 hex digest"))
    else:
        checks.append(Check("statement:payload_digest", PASS, ""))

    checks.extend(_cross_ref_checks(doc.get("cross_refs", [])))
    checks.extend(_subject_checks(doc.get("derived_subject")))
    checks.append(profile_status(doc))
    return checks


def derive_subject(doc: dict) -> dict | None:
    """Return the derived subject record, or None when absent/undeclared."""
    subject = doc.get("derived_subject")
    if isinstance(subject, dict) and subject.get("id"):
        return {"subject_type": subject.get("subject_type"), "id": subject["id"]}
    return None


def profile_status(doc: dict) -> Check:
    """Confirm whether the envelope carries a recognized SCITT profile tag.

    A readable COSE envelope without the profile tag is ``UNKNOWN``: the bytes
    parse, but conformance to the SCITT statement profile is not established.
    """
    envelope = doc.get("envelope")
    if envelope is None:
        envelope = {}
    if not isinstance(envelope, dict):
        return Check("statement:profile", FAIL, "envelope must be an object")
    profile = envelope.get("profile")
    if profile is None:
        pass
    elif not isinstance(profile, str) or not profile.strip():
        return Check("statement:profile", FAIL, "profile tag must be a non-empty string")
    elif profile in RECOGNIZED_PROFILES:
        return Check("statement:profile", PASS, "")
    else:
        return Check("statement:profile", UNKNOWN,
                     "unrecognized SCITT profile tag %r" % (profile,))
    if envelope.get("format") == "cose_sign1":
        return Check("statement:profile", UNKNOWN,
                     "COSE_Sign1 readable but SCITT profile tag absent")
    return Check("statement:profile", UNKNOWN, "no envelope profile declared")
