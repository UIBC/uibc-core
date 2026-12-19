"""Session-bound acceptance profile invariant (C2 / 会话绑定不变量).

Why this exists
---------------
A verifier-side acceptance profile (draft-okutomi-session-bound-agent-identity)
requires six elements to point at the *same* intended interaction:

  1. the authorization grant;
  2. the holder-of-key proof;
  3. the session identifier;
  4. freshness / replay state;
  5. the attestation result;
  6. the local policy.

The core invariant: if any element is missing, the verdict is UNKNOWN (not a
pass); if two elements refer to a different subject, session or audience, that
is a FAIL; only when every element names the same interaction does the profile
bind. This module checks the local record only -- it does not verify a key,
contact a registry, or re-run an attestation.

Shared identifiers that must agree:
  * subject  : grant.subject == holder_key.subject == attestation.subject;
  * session  : grant.session == holder_key.session == session.id;
  * audience : grant.audience == session.audience == policy.audience.
"""

from __future__ import annotations

from .release_gate import FAIL, PASS, UNKNOWN, Check

__all__ = ["binding_report", "check_session_binding"]

VERIFIED = "verified"


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _part(record: dict, name: str) -> dict:
    part = record.get(name)
    return part if isinstance(part, dict) else {}


def _missing(checks: list[Check], name: str, field: str, why: str) -> None:
    checks.append(Check("binding:" + name, UNKNOWN, why))


def check_session_binding(record: dict) -> list[Check]:
    """Validate the session-bound acceptance record's six-element invariant."""
    checks: list[Check] = []

    if not isinstance(record, dict):
        return [Check("binding:record", UNKNOWN, "record is not a record")]

    grant = _part(record, "grant")
    holder = _part(record, "holder_key")
    session = _part(record, "session")
    freshness = _part(record, "freshness")
    attestation = _part(record, "attestation")
    policy = _part(record, "policy")

    # --- Subject agreement -------------------------------------------------
    g_subj, h_subj, a_subj = grant.get("subject"), holder.get("subject"), attestation.get("subject")
    if not _text(g_subj) or not _text(h_subj) or not _text(a_subj):
        missing = [k for k, v in (("grant", g_subj), ("holder_key", h_subj), ("attestation", a_subj)) if not _text(v)]
        checks.append(Check("binding:subject", UNKNOWN, "subject absent in %s" % missing))
    elif not (g_subj == h_subj == a_subj):
        checks.append(Check("binding:subject", FAIL,
                             "subjects differ: %r" % ((g_subj, h_subj, a_subj),)))
    else:
        checks.append(Check("binding:subject", PASS, ""))

    # --- Session agreement -------------------------------------------------
    g_sess, h_sess, s_id = grant.get("session"), holder.get("session"), session.get("id")
    if not _text(g_sess) or not _text(h_sess) or not _text(s_id):
        missing = [k for k, v in (("grant", g_sess), ("holder_key", h_sess), ("session", s_id)) if not _text(v)]
        checks.append(Check("binding:session", UNKNOWN, "session absent in %s" % missing))
    elif not (g_sess == h_sess == s_id):
        checks.append(Check("binding:session", FAIL,
                            "sessions differ: %r" % ((g_sess, h_sess, s_id),)))
    else:
        checks.append(Check("binding:session", PASS, ""))

    # --- Audience agreement ------------------------------------------------
    g_aud, s_aud, p_aud = grant.get("audience"), session.get("audience"), policy.get("audience")
    if not _text(g_aud) or not _text(s_aud) or not _text(p_aud):
        missing = [k for k, v in (("grant", g_aud), ("session", s_aud), ("policy", p_aud)) if not _text(v)]
        checks.append(Check("binding:audience", UNKNOWN, "audience absent in %s" % missing))
    elif not (g_aud == s_aud == p_aud):
        checks.append(Check("binding:audience", FAIL,
                            "audiences differ: %r" % ((g_aud, s_aud, p_aud),)))
    else:
        checks.append(Check("binding:audience", PASS, ""))

    # --- Holder-of-key proof ------------------------------------------------
    proof = holder.get("proof")
    if not _text(proof):
        checks.append(Check("binding:holder-proof", UNKNOWN, "holder-of-key proof absent"))
    else:
        checks.append(Check("binding:holder-proof", PASS, ""))

    # --- Freshness / replay -------------------------------------------------
    nonce = freshness.get("nonce")
    replay = freshness.get("replay")
    if replay is None or nonce is None:
        checks.append(Check("binding:freshness", UNKNOWN, "freshness state incomplete"))
    elif not _text(nonce):
        checks.append(Check("binding:freshness", FAIL, "freshness nonce must be a non-empty string"))
    elif replay is True:
        checks.append(Check("binding:freshness", FAIL, "replay detected"))
    elif replay is not False:
        checks.append(Check("binding:freshness", FAIL, "replay marker must be boolean false"))
    else:
        checks.append(Check("binding:freshness", PASS, ""))

    # --- Attestation result -------------------------------------------------
    result = attestation.get("result")
    if result is None:
        checks.append(Check("binding:attestation", UNKNOWN, "attestation result absent"))
    elif result != VERIFIED:
        checks.append(Check("binding:attestation", FAIL,
                            "attestation result %r is not %s" % (result, VERIFIED)))
    else:
        checks.append(Check("binding:attestation", PASS, ""))

    # --- Local policy -------------------------------------------------------
    required = policy.get("required")
    if not isinstance(required, list) or not required:
        checks.append(Check("binding:policy", UNKNOWN, "policy required list absent"))
    else:
        checks.append(Check("binding:policy", PASS, ""))

    return checks


def binding_report(record: dict) -> dict:
    """Plain-data report: shared identifiers and whether the record binds."""
    if not isinstance(record, dict):
        return {"bound": False, "subject": None, "session": None, "audience": None}

    grant = _part(record, "grant")
    subject = grant.get("subject")
    session_id = grant.get("session")
    audience = grant.get("audience")
    checks = check_session_binding(record)
    bound = bool(checks) and all(c.verdict == PASS for c in checks)

    return {"bound": bool(bound), "subject": subject, "session": session_id, "audience": audience}
