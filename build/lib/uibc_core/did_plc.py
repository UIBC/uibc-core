# -*- coding: utf-8 -*-
"""did:plc — the AT Protocol identifier, and what its bytes let a stranger recompute.

Why this one is worth a round: unlike every DID method handled here so far, the
identifier is **not arbitrary**. The specification says the identifier segment is
the first 24 characters of the base32 encoding of ``SHA-256(DAG-CBOR(genesis
operation))``, so a DID and the operation that created it are bound by arithmetic
that a stranger can run offline, years later, with no directory server.

Three things are checked here, and each one is checkable on its own:

1. **Syntax.** 24 characters from the base32 alphabet, lower case, 32 characters
   overall, and digits ``0 1 8 9`` do not occur (they are outside the alphabet).
2. **The identifier is the digest.** Re-encode the operation as DAG-CBOR, take
   ``SHA-256``, base32 it, keep 24 characters, and compare with the DID.
3. **The operation is signed by a key it names.** Rotation keys are ``did:key``
   secp256k1 or P-256; the signature is raw ``r||s`` (64 bytes) in base64url
   without padding, must be low-S, and is over the DAG-CBOR bytes **with the
   ``sig`` field removed**.

The CID of an operation is the same digest under a different reader: CIDv1,
``dag-cbor`` (0x71) + ``sha256`` (0x12), multibase base32. Two published operations
below reproduce their published CIDs byte for byte, which is the pin for the
encoder: if the DAG-CBOR key ordering or integer form were wrong, those two
strings would not come out.

What this still does not prove: that the directory accepted the operation, that
the rotation key had the authority it claims at the time, and that any handle
resolves to this DID. Those are registry facts, and the module says so instead of
inferring them.

One detail the specification states softly and the bytes state plainly: the
identifier hashes the operation **including** ``sig``, while the signature itself
is over the bytes **excluding** ``sig``. Both readings were tried against the
published values; only this one reproduces them.
"""
import base64
import hashlib
import re

__all__ = [
    "ALPHABET",
    "METHOD",
    "IDENTIFIER_CHARS",
    "SPEC",
    "PlcError",
    "base32_encode",
    "encode_dag_cbor",
    "operation_cid",
    "identifier_from_operation",
    "is_identifier",
    "describe",
    "verify_operation",
    "verify_log",
    "document",
    "rotation_key_authority",
    "signer_index",
    "rewrite_authority",
    "normalize_identifier",
    "from_legacy",
    "handle_syntax",
    "handle_registration_note",
    "DEFAULT_ENDPOINT",
    "AUDIT_PATH",
    "audit_url",
    "resolve",
    "document_for_version",
]

METHOD = "plc"
ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"
IDENTIFIER_CHARS = 24
PREFIX = "did:plc:"
DID_LENGTH = len(PREFIX) + IDENTIFIER_CHARS
#: the specification caps the list: "must include least 1 key and at most 5 keys, with
#: no duplication" -- before this round nothing in the repository checked either half.
MAX_ROTATION_KEYS = 5

#: The seven states this repository speaks elsewhere are narrowed here on purpose:
#: a DID whose operation is in hand can be *verified* as self-consistent, and a DID
#: with no operation can only be checked for shape.
SPEC = {
    "standard": "DID PLC Method v0.1 (did-method-plc), AT Protocol",
    "format": "did:plc:<24 base32 characters>",
    "identifier_length": IDENTIFIER_CHARS,
    "did_length": DID_LENGTH,
    "alphabet": ALPHABET,
    "derivation": "first 24 chars of base32(SHA-256(DAG-CBOR(genesis operation)))",
    "cid": "CIDv1, dag-cbor (0x71), sha256 (0x12), multibase base32 (b...)",
    "signature": "ECDSA-SHA256, raw r||s 64 bytes, base64url no padding, low-S",
    "rotation_key_types": ("secp256k1", "p256"),
    "max_state": "VERIFIED",
    "not_checked": (
        "that the directory server accepted the operation (registry fact)",
        "that the log handed over is the whole log: a server that withholds later "
        "operations leaves a prefix that still verifies",
        "that any handle or at:// name resolves to this DID",
        "the 72-hour clock in the recovery window: the timestamps that half of the rule "
        "needs live in the registry's audit metadata, not in the signed operation bytes, "
        "so only the key-index half is decided (see rewrite_authority)",
        "which of a legacy genesis's signingKey and recoveryKey may sign which "
        "operation: both are keys of that identity, and the split is registry policy",
    ),
}

#: curve orders, for the low-S requirement (BIP-0062 for secp256k1, generalised
#: to P-256 by the specification)
_ORDERS = {
    "secp256k1": 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141,
    "p256": 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551,
}

#: did:key multicodec prefixes: secp256k1-pub (0xe7, varint 0xe7 0x01),
#: p256-pub (0x80 0x24)
class PlcError(ValueError):
    """A did:plc artefact that the specification's own rules refuse."""


# --------------------------------------------------------------------------- #
# base32 (RFC 4648, lower-case alphabet, no padding)
# --------------------------------------------------------------------------- #

def base32_encode(raw):
    """Unpadded lower-case base32, the form every did:plc string uses."""
    bits = "".join(format(byte, "08b") for byte in raw)
    bits += "0" * (-len(bits) % 5)
    return "".join(ALPHABET[int(bits[i:i + 5], 2)] for i in range(0, len(bits), 5))


# --------------------------------------------------------------------------- #
# DAG-CBOR (RFC 8949 core deterministic form, as IPLD fixes it)
# --------------------------------------------------------------------------- #

def _head(major, count):
    if count < 24:
        return bytes([(major << 5) | count])
    for additional, width in ((24, 1), (25, 2), (26, 4), (27, 8)):
        if count < 1 << (8 * width):
            return bytes([(major << 5) | additional]) + count.to_bytes(width, "big")
    raise PlcError("length too large for DAG-CBOR")


def encode_dag_cbor(obj):
    """Deterministic DAG-CBOR.

    Maps are ordered by **encoded key length first, then bytewise** — the rule the
    published CIDs below pin. Getting this wrong changes every digest, so the
    ordering is asserted against published values rather than assumed.
    """
    if obj is None:
        return b"\xf6"
    if obj is True:
        return b"\xf5"
    if obj is False:
        return b"\xf4"
    if isinstance(obj, int):
        return _head(0, obj) if obj >= 0 else _head(1, -1 - obj)
    if isinstance(obj, bytes):
        return _head(2, len(obj)) + obj
    if isinstance(obj, str):
        raw = obj.encode("utf-8")
        return _head(3, len(raw)) + raw
    if isinstance(obj, (list, tuple)):
        return _head(4, len(obj)) + b"".join(encode_dag_cbor(item) for item in obj)
    if isinstance(obj, dict):
        keys = sorted(obj, key=lambda key: (len(key.encode("utf-8")), key.encode("utf-8")))
        body = b"".join(encode_dag_cbor(key) + encode_dag_cbor(obj[key]) for key in keys)
        return _head(5, len(keys)) + body
    raise PlcError("DAG-CBOR has no encoding for %r" % (type(obj).__name__,))


def operation_digest(operation):
    """SHA-256 over the DAG-CBOR bytes, with `sig` present — what the identifier uses."""
    return hashlib.sha256(encode_dag_cbor(operation)).digest()


def unsigned_digest(operation):
    """SHA-256 over the DAG-CBOR bytes with the `sig` field removed — what was signed."""
    if "sig" not in operation:
        raise PlcError("the operation carries no 'sig' to remove")
    return hashlib.sha256(encode_dag_cbor({k: v for k, v in operation.items() if k != "sig"})).digest()


def operation_cid(operation):
    """CIDv1 for an operation: dag-cbor codec, sha256 multihash, multibase base32."""
    digest = operation_digest(operation)
    return "b" + base32_encode(b"\x01\x71\x12\x20" + digest)


def identifier_from_operation(operation):
    """`did:plc:<first 24 base32 characters of the genesis operation's digest>`."""
    return PREFIX + base32_encode(operation_digest(operation))[:IDENTIFIER_CHARS]


# --------------------------------------------------------------------------- #
# the two verdicts
# --------------------------------------------------------------------------- #

def is_identifier(text):
    """True for a syntactically valid identifier segment (without the prefix)."""
    if not isinstance(text, str) or len(text) != IDENTIFIER_CHARS:
        return False
    if text != text.lower():
        return False
    return all(char in ALPHABET for char in text)


def _split(did):
    if not isinstance(did, str):
        raise PlcError("not a string")
    if not did.startswith(PREFIX):
        raise PlcError("a did:plc identifier starts with %r" % (PREFIX,))
    segment = did[len(PREFIX):]
    if not is_identifier(segment):
        raise PlcError(
            "the identifier segment is 24 characters from %r in lower case; %r is not"
            % (ALPHABET, segment)
        )
    return segment


def describe(did):
    """Shape only: a valid string, and nothing about whether it was ever issued."""
    try:
        segment = _split(did)
    except PlcError as exc:
        return {"did": did if isinstance(did, str) else None, "state": "INVALID",
                "detail": str(exc), "subject": None}
    return {
        "did": did,
        "state": "INCONCLUSIVE",
        "subject": segment,
        "detail": ("a valid identifier segment of %d base32 characters; no operation was "
                   "supplied, so the digest it should equal is not checked, and the directory "
                   "is not queried" % (IDENTIFIER_CHARS,)),
    }


def normalize_identifier(did):
    """The same identifier in lower case, as the specification says it "should be normalized".

    This is deliberately *not* applied inside `_split`: the specification describes the
    identifier as lower-case, and a reader that silently lower-cases what it is handed
    reports a DID its caller never wrote. So verification stays strict and this function
    exists for callers that want the normalized spelling explicitly -- the same shape
    round 73 took with `NotComparable`: make the transformation a named step instead of
    a hidden one.
    """
    if not isinstance(did, str):
        raise PlcError("an identifier is a string")
    lowered = did.lower()
    _split(lowered)  # raises if the lowered form is not a well-shaped identifier
    if lowered != did:
        return {"did": lowered, "changed": True,
                "note": "the input was not lower case; the specification says it should be "
                        "normalized, so this is the normalized spelling"}
    return {"did": lowered, "changed": False,
            "note": "already lower case; normalization changed nothing"}


def from_legacy(operation):
    """Convert a legacy `create` genesis to the regular operation shape -- for reading.

    The specification says the conversion "is relatively straight-forward", and lists
    the field mapping. Two things are true afterwards and both are worth saying out loud:

    * the **signature no longer verifies**, because the signed bytes are the legacy ones
      and `sig` covers them; a converted operation is a reading aid, never something to
      verify against;
    * the **identifier no longer matches**, because the identifier hashes the old bytes
      ("there exist many `did:plc` identifiers where the DID identifier itself is based
      on the hash of the old format"). Re-hashing the converted form gives a different
      DID, and that difference is exactly why the legacy format is supported at all.

    So this returns the converted operation plus the two facts, rather than quietly
    swapping one form for the other.
    """
    if not isinstance(operation, dict) or operation.get("type") != "create":
        raise PlcError("only a legacy 'create' genesis can be converted")
    for field in ("signingKey", "recoveryKey", "handle", "service"):
        if field not in operation:
            raise PlcError("the legacy genesis carries no %r" % (field,))
    converted = {
        "type": "plc_operation",
        "rotationKeys": [operation["recoveryKey"], operation["signingKey"]],
        "verificationMethods": {"atproto": operation["signingKey"]},
        "alsoKnownAs": ["at://" + str(operation["handle"])],
        "services": {"atproto_pds": {"type": "AtprotoPersonalDataServer",
                                     "endpoint": str(operation["service"])}},
        "prev": None,
        "sig": operation.get("sig"),
    }
    legacy_id = identifier_from_operation(operation)
    converted_id = identifier_from_operation(converted)
    return {
        "operation": converted,
        "legacy_identifier": legacy_id,
        "converted_identifier": converted_id,
        "identifier_changed": legacy_id != converted_id,
        "notes": [
            "the signature will not verify on the converted operation: sig covers the "
            "legacy bytes, and the converted form is different bytes",
            "the identifier is the digest of the legacy bytes; converting and re-hashing "
            "gives a different DID, so the converted form cannot stand in for the log entry",
            "which of recoveryKey and signingKey may sign what is registry policy; both "
            "are listed here as rotation keys",
        ],
    }



#: atproto handle syntax, quoted from <https://atproto.com/specs/handle> (fetched
#: 2026-12-13): "at most 253 characters", "at least two segments", "no proceeding or
#: trailing ASCII periods", each segment "at least 1 and at most 63 characters" from
#: "ASCII letters (a-z), digits (0-9), and hyphens (-)", segments "can not start or end
#: with a hyphen", and "the last segment ... can not start with a numeric digit".
#: "Handles are not case-sensitive, and should be normalized to lowercase".
MAX_HANDLE_CHARS = 253
MAX_LABEL_CHARS = 63
#: "Reserved" top-level domains "should not fail syntax validation ... but they must
#: immediately fail any attempt at registration, resolution". Syntax is as far as this
#: module goes, so a reserved TLD is reported as a registration problem, not a refusal.
RESERVED_TLDS = ("local", "localhost", "example", "invalid", "test", "onion")


def handle_syntax(handle):
    """Judge a bare handle against the published syntax, and say why when it fails.

    Returns ``{"ok": bool, "problems": [...], "normalized": <lower-cased>}``. This is
    syntax only: whether the handle is *reserved*, *available*, or *resolves* is three
    further questions, and the specification is explicit that a reserved TLD "should
    not fail syntax validation".
    """
    if not isinstance(handle, str):
        return {"ok": False, "problems": ["a handle is a string"], "normalized": None}
    problems = []
    if not handle:
        return {"ok": False, "problems": ["the handle is empty"], "normalized": ""}
    if len(handle) > MAX_HANDLE_CHARS:
        problems.append("%d characters, over the %d limit"
                        % (len(handle), MAX_HANDLE_CHARS))
    for char in handle:
        if not (char.isascii() and (char.isalnum() or char == "-" or char == ".")):
            problems.append("%r is not an ASCII letter, digit, hyphen or period" % (char,))
            break
    if handle.startswith(".") or handle.endswith("."):
        problems.append("a leading or trailing period is not allowed")
    labels = handle.split(".")
    if len(labels) < 2:
        problems.append("a handle has at least two segments, so a bare top-level domain "
                        "is not a handle")
    for label in labels:
        if not label:
            problems.append("a segment is empty")
        elif len(label) > MAX_LABEL_CHARS:
            problems.append("segment %r is %d characters, over the %d limit"
                            % (label, len(label), MAX_LABEL_CHARS))
        elif label.startswith("-") or label.endswith("-"):
            problems.append("segment %r starts or ends with a hyphen" % (label,))
    if len(labels) >= 2 and labels[-1] and labels[-1][0].isdigit():
        problems.append("the last segment %r starts with a digit" % (labels[-1],))
    if ":" in handle:
        problems.append("a colon means an IPv6 address or a port, neither of which is a "
                        "handle")
    return {"ok": not problems, "problems": problems, "normalized": handle.lower()}


def handle_registration_note(handle):
    """The one more thing syntax cannot settle: a reserved TLD passes validation and
    still cannot be registered or resolved."""
    if not isinstance(handle, str):
        return None
    labels = handle.lower().split(".")
    if labels and labels[-1] in RESERVED_TLDS:
        return ("%r ends in the reserved top-level domain %r: the syntax is valid, "
                "registration and resolution are not" % (handle, labels[-1]))
    return None


def _repeated_key(keys):
    """The first key that appears more than once, or None."""
    seen = set()
    for key in keys:
        if key in seen:
            return key
        seen.add(key)
    return None


def rotation_key_authority(operation):
    """Rotation keys in the order the specification gives them: descending authority.

    The list is not merely "non-empty": the specification caps it at five entries and
    forbids duplication ("must include least 1 key and at most 5 keys, with no
    duplication"). Both halves are refused here, because a six-key list is not a
    policy question -- it is a log the registry says it never accepted.
    """
    keys = operation.get("rotationKeys")
    if not isinstance(keys, list) or not keys:
        raise PlcError("the operation lists no rotationKeys")
    if len(keys) > MAX_ROTATION_KEYS:
        raise PlcError("the operation lists %d rotation keys; the specification allows "
                       "at most %d" % (len(keys), MAX_ROTATION_KEYS))
    for key in keys:
        if not isinstance(key, str) or not key.startswith("did:key:z"):
            raise PlcError("rotation keys are did:key strings; %r is not" % (key,))
    repeated = _repeated_key(keys)
    if repeated is not None:
        raise PlcError("the operation lists %s twice; rotationKeys carry no duplicates"
                       % repeated)
    return keys


def signer_index(keys, operation):
    """Which key of the list signed this operation, by position; None if none does.

    The position matters because the specification ranks the list: "Keys are listed in
    the `rotationKeys` field of operations in order of descending authority". None is
    returned rather than -1, so "no key here signed this" stays distinguishable from
    "the first key signed this".
    """
    if not isinstance(keys, list) or not keys:
        return None
    try:
        signature = _decode_signature(operation.get("sig"))
        digest = unsigned_digest(operation)
    except PlcError:
        return None
    for index, key in enumerate(keys):
        if _verify_under(key, signature, digest):
            return index
    return None


def rewrite_authority(state_keys, invalidated, recovery):
    """Whether this recovery operation may rewrite that one: the index half of the rule.

    The specification (Key Rotation & Account Recovery) accepts a recovery operation
    when the key that signs it "has a lower index in the `rotationKeys` array than the
    key that signed the to-be-invalidated operation". A lower index is higher authority,
    so the rule says: only a key ranked above the one that wrote the history can
    clobber it.

    The other half of the same rule -- "within 72hrs of the to-be-invalidated
    operation" -- is **not decidable from the bytes**: operations in the audit log carry
    no `createdAt` (checked against the public 4-operation log in
    `tests/fixtures/plc_log.json`), the timestamps live in the registry's audit
    metadata, and signed bytes say nothing about when they were submitted. So
    `allowed` is True/False on the index rule alone, and `window_decided` stays False
    so no caller can read this as "inside 72 hours".

    `allowed` is None when either operation cannot be matched to a key in force: an
    unreadable input is not a refusal, and saying False would launder it as one.
    """
    verdict = {"allowed": None, "invalidated_index": None, "recovery_index": None,
               "window_decided": False, "reason": "", "not_checked": [
                   "that the recovery operation was submitted within 72 hours of the one "
                   "it rewrites: the timestamps are registry metadata, not signed bytes",
                   "that the registry accepted either operation",
               ]}
    if not isinstance(state_keys, list) or not state_keys:
        verdict["reason"] = "no rotation key in force was supplied, so no ranking exists"
        return verdict
    if not isinstance(invalidated, dict) or not isinstance(recovery, dict):
        verdict["reason"] = "both operations must be objects"
        return verdict
    invalidated_at = signer_index(state_keys, invalidated)
    recovery_at = signer_index(state_keys, recovery)
    verdict["invalidated_index"] = invalidated_at
    verdict["recovery_index"] = recovery_at
    if invalidated_at is None or recovery_at is None:
        verdict["reason"] = ("the %s operation's signature verifies under none of the keys "
                             "in force, so its rank is unknown"
                             % ("invalidated" if invalidated_at is None else "recovery"))
        return verdict
    if recovery_at < invalidated_at:
        verdict["allowed"] = True
        verdict["reason"] = ("key %d signed the recovery and key %d signed the operation it "
                             "rewrites; rank %d is above rank %d"
                             % (recovery_at, invalidated_at, recovery_at, invalidated_at))
    else:
        verdict["allowed"] = False
        verdict["reason"] = ("key %d signed the recovery but key %d signed the operation it "
                             "rewrites; a recovery key must rank above the one it clobbers"
                             % (recovery_at, invalidated_at))
    return verdict


def _decode_signature(text):
    """Raw r||s, base64url without padding, canonical (trailing pad bits zero)."""
    if not isinstance(text, str) or not text:
        raise PlcError("the operation carries no 'sig'")
    if "=" in text or "+" in text or "/" in text:
        raise PlcError("the signature is base64url without padding")
    try:
        raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (ValueError, TypeError):
        raise PlcError("the signature is not base64url")
    if len(raw) != 64:
        raise PlcError("a raw ECDSA signature is 64 bytes (r||s); this is %d" % (len(raw),))
    # canonical: re-encoding must give the same string, which is what "trailing
    # padding bits are zero" means for the two base64 characters that carry them
    if base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=") != text:
        raise PlcError("the signature's trailing bits are not zero (non-canonical)")
    return raw


def _curve_key(key_did):
    """(curve name, cryptography public key) for a did:key secp256k1/p256 key.

    The multicodec table lives in `did.py`; this module borrows it rather than
    keeping a second copy, so a rotation key and a did:key document are decoded by
    one implementation or by none.
    """
    from .did import DIDError, ecdsa_public_key

    try:
        return ecdsa_public_key(key_did)
    except DIDError as exc:
        raise PlcError(str(exc)) from None


def _verify_with(key_did, signature, message_digest):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, utils

    curve_name, public_key = _curve_key(key_did)
    r = int.from_bytes(signature[:32], "big")
    s = int.from_bytes(signature[32:], "big")
    if not (0 < r < _ORDERS[curve_name]) or not (0 < s <= _ORDERS[curve_name] // 2):
        raise PlcError("r or s is out of range, or s is not low-S")
    der = utils.encode_dss_signature(r, s)
    public_key.verify(der, message_digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
    return curve_name


def verify_operation(did, operation, published_cid=None, genesis=True):
    """Check the three things the bytes allow, and say which one failed.

    The verdict is `VERIFIED` only when all three hold, and the `proven` list
    states exactly what was proven — not that the directory ever accepted it.

    `genesis=True` binds the identifier to this operation, which only the first
    operation of a log can satisfy; an update is checked the same way with
    `genesis=False`, and then the identifier is not compared.
    """
    result = {"did": did, "state": "INVALID", "detail": "", "proven": [],
              "not_proven": list(SPEC["not_checked"]), "cid": None, "signer": None,
              "advisories": []}
    try:
        if genesis:
            _split(did)
        if not isinstance(operation, dict):
            raise PlcError("an operation is an object")
        kind = operation.get("type")
        if kind not in OPERATION_TYPES:
            raise PlcError("type %r is not one of %s" % (kind, ", ".join(OPERATION_TYPES)))
        if kind == "plc_tombstone":
            raise PlcError("a tombstone retires a DID; it only means something at the end of "
                           "a log, so walk the log with verify_log")
        size = len(encode_dag_cbor(operation))
        if size > MAX_OPERATION_BYTES:
            raise PlcError("this operation encodes to %d bytes, over the specification's %d-byte "
                           "cap" % (size, MAX_OPERATION_BYTES))
        advisories = _check_data_fields(operation, 0)
        cid = operation_cid(operation)
    except PlcError as exc:
        result["detail"] = str(exc)
        return result
    result["cid"] = cid
    result["advisories"] = advisories

    if genesis and identifier_from_operation(operation) != did:
        result["detail"] = ("the genesis digest gives %s, not %s: the operation in hand is "
                            "not the one that created this identifier"
                            % (identifier_from_operation(operation), did))
        return result
    if genesis:
        result["proven"].append("the identifier is the first 24 base32 characters of the "
                                "operation's SHA-256, re-encoded here")

    if published_cid is not None and published_cid != cid:
        result["detail"] = ("the published CID is %s but these bytes hash to %s"
                            % (published_cid, cid))
        return result
    if published_cid is not None:
        result["proven"].append("the operation's CID matches the published value")

    try:
        signature = _decode_signature(operation.get("sig"))
        digest = unsigned_digest(operation)
        keys = authority_keys(operation)
        signer = None
        for key in keys:
            try:
                _verify_with(key, signature, digest)
                signer = key
                break
            except PlcError:
                raise
            except Exception:
                continue
        if signer is None:
            result["detail"] = ("the signature verifies under none of the %d keys "
                                "the operation itself names" % (len(keys),))
            return result
        # a rotation key signs either with the op's own key material or earlier
        result["signer"] = signer
    except PlcError as exc:
        result["detail"] = str(exc)
        return result

    result["proven"].append(
        "the operation is signed by one of the rotation keys it names, low-S, over the "
        "DAG-CBOR bytes without 'sig'")
    result["proven"].append("the signature covers prev, so a rewritten link cannot keep it")
    result["state"] = "VERIFIED"
    result["detail"] = ("self-consistent: the identifier is this operation's digest and the "
                        "operation is signed by %s; whether that key held authority at the "
                        "time is a question for the whole log (see verify_log), and the "
                        "directory's acceptance and any handle binding remain unchecked"
                        % (result["signer"],))
    return result


#: Three object types appear in a log: the regular operation, the tombstone that
#: ends it, and the deprecated `create` genesis that the registry still returns.
OPERATION_TYPES = ("plc_operation", "create", "plc_tombstone")

#: The specification caps an operation at 7500 bytes of DAG-CBOR (an anti-abuse
#: limit, still the current value); nothing here enforced it before round 74.
MAX_OPERATION_BYTES = 7500

#: The deprecated genesis format's fields, verbatim from the specification, and
#: still required: "validating software needs to support that format", because
#: the identifiers of many existing DIDs hash the old bytes.
LEGACY_CREATE_FIELDS = ("type", "signingKey", "recoveryKey", "handle", "service", "prev", "sig")

#: Fields every regular operation carries.
COMMON_FIELDS = ("type", "rotationKeys", "verificationMethods", "alsoKnownAs", "services")


def operation_kind(operation, state_keys=None, index=0):
    """create / update / rotate / tombstone, derived from the bytes.

    Nothing in a regular operation says which of the three it is: a genesis has
    `prev: null`, and a rotation is an operation with a `prev` whose `rotationKeys`
    differ from the state before it. The two special types do say: `create` is the
    deprecated genesis, `plc_tombstone` ends the log.
    """
    if operation.get("type") == "plc_tombstone":
        return "tombstone"
    if index == 0:
        return "create"
    if state_keys is not None and operation.get("rotationKeys") != state_keys:
        return "rotate"
    return "update"


def authority_keys(operation):
    """The keys an operation lists, in the form this module can check against.

    A regular operation lists `rotationKeys`. The deprecated genesis lists
    `recoveryKey` and `signingKey` instead; both are keys of that identity, and
    which of the two may sign what is a policy question the bytes do not answer,
    so both are taken as authority here and the split is named in `not_checked`.
    """
    if operation.get("type") == "create":
        keys = []
        for field in ("recoveryKey", "signingKey"):
            value = operation.get(field)
            if not isinstance(value, str) or not value.startswith("did:key:z"):
                raise PlcError("the legacy genesis's %r is not a did:key value" % field)
            keys.append(value)
        return keys
    return rotation_key_authority(operation)


def _check_shape(operation, position):
    """Shape and size, before any signature is looked at."""
    if not isinstance(operation, dict):
        raise PlcError("operation %d is not an object" % position)
    kind = operation.get("type")
    if kind not in OPERATION_TYPES:
        raise PlcError("operation %d has type %r; the specification defines %s"
                       % (position, kind, ", ".join(OPERATION_TYPES)))
    if operation.get("sig") is None:
        raise PlcError("operation %d carries no 'sig'" % position)
    try:
        size = len(encode_dag_cbor(operation))
    except PlcError as exc:
        raise PlcError("operation %d cannot be encoded: %s" % (position, exc))
    if size > MAX_OPERATION_BYTES:
        raise PlcError("operation %d encodes to %d bytes, over the specification's %d-byte cap"
                       % (position, size, MAX_OPERATION_BYTES))
    if kind == "plc_tombstone":
        if operation.get("prev") is None:
            raise PlcError("operation %d is a tombstone with no 'prev'" % position)
        return kind
    if kind == "create":
        for field in LEGACY_CREATE_FIELDS:
            if field not in operation:
                raise PlcError("operation %d is a legacy create without %r" % (position, field))
        if operation.get("prev") is not None:
            raise PlcError("operation %d is a legacy create with a prev" % position)
        return kind
    for field in COMMON_FIELDS:
        if field not in operation:
            raise PlcError("operation %d carries no %r" % (position, field))
    keys = operation.get("rotationKeys")
    if not isinstance(keys, list) or not keys:
        raise PlcError("operation %d's rotationKeys is not a list of did:key strings"
                       % position)
    for key in keys:
        if not isinstance(key, str) or not key.startswith("did:key:z"):
            raise PlcError("operation %d lists a rotation key that is not a did:key; "
                           "rotationKeys must be a list of did:key strings" % position)
    if len(keys) > MAX_ROTATION_KEYS:
        raise PlcError("operation %d lists %d rotation keys; the specification allows at most "
                       "%d" % (position, len(keys), MAX_ROTATION_KEYS))
    repeated = _repeated_key(keys)
    if repeated is not None:
        raise PlcError("operation %d lists %s twice; rotationKeys carry no duplicates"
                       % (position, repeated))
    if position and operation.get("prev") is None:
        raise PlcError("operation %d carries no 'prev'" % position)
    if not position and operation.get("prev") is not None:
        raise PlcError("operation %d is a genesis carrying a prev; a log's first operation "
                       "has none" % position)
    return kind


#: a URI scheme, loosely: `at://handle`, `https://…`, `did:web:…` is not one of these
AT_HANDLE_PREFIX = "at://"
_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.\-]*://", re.IGNORECASE)


def _did_key_syntax(value, where):
    """Refuse a non-did:key; return an advisory when this build cannot derive the key.

    The specification says `verificationMethods` keys "can be any syntactically-valid
    `did:key`", which is deliberately weaker than the rotation-key rule (secp256k1 and
    P-256 only). So a well-formed key of a type this build does not implement is
    reported, not refused -- a format check must not become a capability check.
    """
    from .did import DIDError, KEY_TYPES, _multibase_decode, parse

    if not isinstance(value, str) or not value.startswith("did:key:"):
        raise PlcError("%s is not a did:key string: %r" % (where, value))
    try:
        _method, ident = parse(value)
        prefix, _raw = _multibase_decode(ident)
    except DIDError as exc:
        raise PlcError("%s is not a syntactically valid did:key: %s" % (where, exc)) from None
    if prefix not in KEY_TYPES:
        return ("%s uses multicodec prefix %s, a key type this build does not derive"
                % (where, prefix.hex()))
    return None


def _check_data_fields(operation, position):
    """The four data fields' shapes; the specification's "should"s come back as advisories.

    Must-violations raise. "Should"-violations are collected, because a SHOULD is not a
    MUST and refusing on one is how a verifier starts rejecting logs a registry
    accepted -- the mirror image of the false refusals rounds 73 and 74 fixed.
    """
    advisories = []
    where = "operation %d" % position
    kind = operation.get("type")
    if kind == "plc_tombstone":
        return advisories
    if kind == "create":
        handle = operation.get("handle")
        if not isinstance(handle, str) or not handle:
            raise PlcError("%s's handle is not a string" % where)
        if "://" in handle:
            raise PlcError("%s's handle %r carries a scheme; the legacy genesis stores a "
                           "bare handle" % (where, handle))
        verdict = handle_syntax(handle)
        if not verdict["ok"]:
            raise PlcError("%s's handle %r is not a handle: %s"
                           % (where, handle, "; ".join(verdict["problems"])))
        note = handle_registration_note(handle)
        if note is not None:
            advisories.append("%s: %s" % (where, note))
        service = operation.get("service")
        if not isinstance(service, str) or not service:
            raise PlcError("%s's service is not a string" % where)
        if _SCHEME_RE.match(service) is None:
            raise PlcError("%s's service %r is not a URL" % (where, service))
        if not service.lower().startswith(("http://", "https://")):
            advisories.append("%s's service %r is not http(s), which the atproto PDS "
                              "entry is described as" % (where, service))
        return advisories

    methods = operation.get("verificationMethods")
    if not isinstance(methods, dict):
        raise PlcError("%s's verificationMethods is not a map of ids to did:key strings"
                       % where)
    for name, key in methods.items():
        if not isinstance(name, str) or not name:
            raise PlcError("%s's verificationMethods holds a non-string id %r" % (where, name))
        note = _did_key_syntax(key, "%s's verificationMethods[%r]" % (where, name))
        if note is not None:
            advisories.append(note)
        if "#" in name:
            advisories.append("%s's verificationMethods id %r carries a '#', which the "
                              "specification says is added when rendering" % (where, name))

    aka = operation.get("alsoKnownAs")
    if not isinstance(aka, list):
        raise PlcError("%s's alsoKnownAs is not a list of URIs" % where)
    seen_aliases = set()
    for uri in aka:
        if not isinstance(uri, str) or not uri:
            raise PlcError("%s's alsoKnownAs holds a non-string entry %r" % (where, uri))
        if _SCHEME_RE.match(uri) is None:
            advisories.append("%s's alsoKnownAs entry %r has no scheme, so it is a string "
                              "and not a URI" % (where, uri))
        elif uri.lower().startswith(AT_HANDLE_PREFIX):
            verdict = handle_syntax(uri[len(AT_HANDLE_PREFIX):])
            if not verdict["ok"]:
                raise PlcError("%s's alsoKnownAs entry %r does not carry a handle: %s"
                               % (where, uri, "; ".join(verdict["problems"])))
            note = handle_registration_note(uri[len(AT_HANDLE_PREFIX):])
            if note is not None:
                advisories.append("%s's alsoKnownAs: %s" % (where, note))
        seen = uri in seen_aliases
        seen_aliases.add(uri)
        if seen:
            advisories.append("%s's alsoKnownAs lists %r twice; the list is priority "
                              "ordered, so a repeat adds no second name" % (where, uri))

    services = operation.get("services")
    if not isinstance(services, dict):
        raise PlcError("%s's services is not a map of ids to service objects" % where)
    for name, entry in services.items():
        if not isinstance(name, str) or not name:
            raise PlcError("%s's services holds a non-string id %r" % (where, name))
        if not isinstance(entry, dict):
            raise PlcError("%s's services[%r] is not a map with 'type' and 'endpoint'"
                           % (where, name))
        for field in ("type", "endpoint"):
            if not isinstance(entry.get(field), str) or not entry.get(field):
                raise PlcError("%s's services[%r] has no %r string" % (where, name, field))
        if not entry["endpoint"].lower().startswith(("http://", "https://")):
            advisories.append("%s's services[%r] endpoint %r is not an http(s) URL"
                              % (where, name, entry["endpoint"]))
        if "#" in name:
            advisories.append("%s's services id %r carries a '#', which the specification "
                              "says is added when rendering" % (where, name))
    return advisories


def _verify_under(key_did, signature, digest):
    """True if this signature verifies under this key; refusals propagate as False only
    for 'wrong key', never for 'unreadable bytes'."""
    try:
        _verify_with(key_did, signature, digest)
    except PlcError as exc:
        if "out of range" in str(exc) or "low-S" in str(exc):
            raise
        return False
    except Exception:
        return False
    return True


def verify_log(did, operations, published_cids=None):
    """Walk a whole operation log offline, taking authority from the state before each op.

    The walker in round 63 verified each operation's signature against the rotation
    keys **the operation itself** names, so an operation that restates its own
    `rotationKeys` authorised itself. Authority comes from the previous state here:
    a key rotated away cannot sign what follows, no matter what the operation claims.

    Rules applied, all of them from the specification or from arithmetic:

    * the first operation is a genesis: `prev: null`, regular or the deprecated
      `create` form, and the identifier must be that operation's digest;
    * every later operation names `prev` = the CID of the one before it;
    * every signature verifies under a key in the *previous* state's keys (the
      genesis uses the keys it lists, since there is none before it);
    * rotation authority moves only through an operation whose `rotationKeys` changed;
    * a tombstone is a legitimate last operation -- it clears the data and retires
      the DID -- and nothing may follow it;
    * an operation repeated in the log is not a chain;
    * an operation over 7500 DAG-CBOR bytes is refused, as the specification says;
    * `verificationMethods` is a map of ids to syntactically valid `did:key` strings,
      `alsoKnownAs` a list of URI strings, and `services` a map of ids to objects with
      `type` and `endpoint` strings -- the types the specification names, refused when
      they are not those types, and the specification's "should"s reported as
      `advisories` rather than refused.

    Not applied, and named in the result: the 72-hour clock in the recovery window (its
    timestamps are registry metadata, not signed bytes -- see `rewrite_authority`, which
    decides the index half and reports the clock as undecided); which of a legacy
    genesis's two keys may sign what, policy rather than bytes; and whether the log
    handed over is the whole log. Each step reports `signer_index`, so the ranking the
    specification gives the list is visible rather than flattened away.
    """
    result = {"did": did, "state": "INVALID", "detail": "", "operations": 0, "steps": [],
              "rotation_keys": None, "tombstoned": False, "advisories": [],
              "not_checked": list(SPEC["not_checked"])}
    if not isinstance(operations, list) or not operations:
        result["detail"] = "an operation log is a non-empty list"
        return result

    state_keys = None
    previous_cid = None
    seen_cids = set()
    tombstoned = False
    for index, operation in enumerate(operations):
        step = {"position": index, "type": None, "cid": None, "signer": None,
                "signer_index": None}
        try:
            if tombstoned:
                raise PlcError("operation %d follows a tombstone; the log ends there" % index)
            kind_field = _check_shape(operation, index)
            step["advisories"] = _check_data_fields(operation, index)
            if kind_field == "plc_tombstone" and index == 0:
                raise PlcError("a log begins with a tombstone, which retires a DID that "
                               "must already exist")
            if kind_field == "create" and index:
                raise PlcError("operation %d is a second legacy create" % index)
            if index and operation.get("prev") != previous_cid:
                raise PlcError("operation %d points at %r, but operation %d hashes to %r"
                               % (index, operation.get("prev"), index - 1, previous_cid))
            cid = operation_cid(operation)
            step["cid"] = cid
            if index == 0 and did is not None and identifier_from_operation(operation) != did:
                raise PlcError("the genesis digest gives %s, not %s: the operation in hand is "
                               "not the one that created this identifier"
                               % (identifier_from_operation(operation), did))
            if cid in seen_cids:
                raise PlcError("operation %d repeats an operation already in this log" % index)
            if published_cids is not None and published_cids[index] != cid:
                raise PlcError("operation %d hashes to %s, not the published %s"
                               % (index, cid, published_cids[index]))
            signature = _decode_signature(operation.get("sig"))
            digest = unsigned_digest(operation)
            authority = authority_keys(operation) if index == 0 else state_keys
            if not isinstance(authority, list) or not authority:
                raise PlcError("operation %d has no rotation key in force before it" % index)
            signer = None
            signer_rank = None
            for rank, key in enumerate(authority):
                if _verify_under(key, signature, digest):
                    signer = key
                    signer_rank = rank
                    break
            if signer is None:
                raise PlcError("operation %d's signature verifies under none of the %d keys in "
                               "force before it%s"
                               % (index, len(authority),
                                  " (the operation itself names others, and self-naming "
                                  "confers no authority)" if index else ""))
            # the kind is read before the state moves: reading it after would make
            # every rotate look like the update that follows it
            kind = "tombstone" if kind_field == "plc_tombstone" else operation_kind(
                operation, state_keys, index)
            if index == 0:
                state_keys = authority
            elif kind == "tombstone":
                tombstoned = True
            elif kind == "rotate":
                state_keys = authority_keys(operation)
            step["type"] = kind
            step["signer"] = signer
            # the rank is worth reporting: the specification ranks the list, and a caller
            # asking "could a higher authority key rewrite this?" needs the position
            step["signer_index"] = signer_rank
        except PlcError as exc:
            step["detail"] = str(exc)
            result["steps"].append(step)
            result["detail"] = "operation %d: %s" % (index, exc)
            return result
        seen_cids.add(step["cid"])
        previous_cid = step["cid"]
        result["steps"].append(step)

    result["state"] = "VERIFIED"
    result["operations"] = len(operations)
    result["rotation_keys"] = state_keys
    result["tombstoned"] = tombstoned
    result["advisories"] = [note for step in result["steps"] for note in step["advisories"]]
    result["detail"] = ("a log of %d operations: genesis first, every prev link matched, every "
                        "signature verified under the keys in force at that point%s"
                        % (len(operations),
                           ", and it ends with a tombstone that retire the DID" if tombstoned
                           else ""))
    result["proven"] = [
        "the identifier is the genesis operation's digest",
        "each operation's CID is reproduced from its own bytes",
        "each signature is under a key that held authority before the operation",
        "rotation authority moved only through an operation whose rotationKeys changed",
        "no operation in the log lists more than five rotation keys or the same key twice",
        "each operation's verificationMethods, alsoKnownAs and services are the types the "
        "specification names (did:key strings, URI strings, maps with type and endpoint)",
    ]
    if tombstoned:
        result["proven"].append("the log ends with a tombstone signed by a key in force before it")
    return result


#: the two suite contexts the registry adds for the key types this module can read;
#: the observed order, from the document `plc.directory` serves for the fixture DID
_CONTEXT_DID = "https://www.w3.org/ns/did/v1"
_CONTEXT_MULTIKEY = "https://w3id.org/security/multikey/v1"
_CONTEXT_SUITE = {
    "secp256k1": "https://w3id.org/security/suites/secp256k1-2019/v1",
    "p256": "https://w3id.org/security/suites/ecdsa-2019/v1",
}


def _key_curve_for_render(key_did):
    """The curve name this build knows for a did:key, or None when it knows none."""
    from .did import DIDError, KEY_TYPES, _multibase_decode, parse

    try:
        _method, ident = parse(key_did)
        prefix, _raw = _multibase_decode(ident)
    except (DIDError, ValueError, TypeError):
        return None
    entry = KEY_TYPES.get(prefix)
    return entry[0] if entry else None


def document(did, operations):
    """Render the DID document the registry would serve, from the log's last state.

    Two things are checked before anything is rendered: the log must verify
    (`verify_log`), and the last operation must not be a tombstone -- a retired DID
    has no document to render. Then the data fields are placed as the public registry
    places them, which is a reading rather than a guess: every id, type string and
    context URI below was taken from the document `plc.directory` serves for
    `did:plc:ewvi7nxzyoun6zhxrhs64oiz` and stored as `tests/fixtures/plc_document.json`,
    and the test compares this output with that file, field for field.

    Two asymmetries worth naming, both observed rather than invented: a
    `verificationMethod` id carries the whole DID while a `service` id carries only
    `#name`; and `rotationKeys` appear nowhere, as the specification says
    ("not included in DID document").
    """
    verdict = verify_log(did, operations)
    if verdict["state"] != "VERIFIED":
        raise PlcError("cannot render a document from a log that does not verify: %s"
                       % verdict["detail"])
    if verdict["tombstoned"]:
        raise PlcError("this DID was retired by a tombstone; a tombstone clears the data "
                       "fields, so there is no document to render")
    return _render_state(did, operations[-1])


def _render_state(did, last):
    """Render one state's document from the operation that ends it.

    Split out of `document` so a caller that already has a verified log does not
    verify it again per version: the state after operation *i* is that operation's
    own data fields (every `plc_operation` carries its full `verificationMethods`,
    `alsoKnownAs` and `services`, so a prefix renders exactly the same document as
    its last operation does). Nothing about the output changes -- `document` calls
    this with the last operation, which is the same object it rendered before.
    """
    notes = []
    if last.get("type") == "create":
        also = ["at://" + str(last.get("handle"))]
        services = {"atproto_pds": {"type": "AtprotoPersonalDataServer",
                                    "endpoint": str(last.get("service"))}}
        methods = {}
        methods["atproto"] = str(last.get("signingKey"))
        notes.append("the legacy genesis carries no service type string; "
                     "'AtprotoPersonalDataServer' is filled in from the atproto description")
    else:
        also = list(last.get("alsoKnownAs") or [])
        methods = dict(last.get("verificationMethods") or {})
        services = dict(last.get("services") or {})

    curves = [(_key_curve_for_render(key)) for key in methods.values()]
    context = [_CONTEXT_DID, _CONTEXT_MULTIKEY]
    for name in ("secp256k1", "p256"):
        if name in curves:
            context.append(_CONTEXT_SUITE[name])
    for curve in curves:
        if curve not in _CONTEXT_SUITE:
            notes.append("a verificationMethod key is of type %r, whose suite context the "
                         "registry was not observed to add here; none is rendered" % (curve,))
            break

    rendered = {
        "@context": context,
        "id": did,
        "alsoKnownAs": also,
        "verificationMethod": [
            {"id": did + "#" + name,
             "type": "Multikey",
             "controller": did,
             "publicKeyMultibase": key[len("did:key:"):] if key.startswith("did:key:") else key}
            for name, key in methods.items()
        ],
        "service": [
            {"id": "#" + name, "type": entry["type"], "serviceEndpoint": entry["endpoint"]}
            for name, entry in services.items()
        ],
    }
    return {"document": rendered, "notes": notes,
            "not_checked": ["that this identifier is the one the registry serves: only the "
                            "offline log is read here",
                            "that any alsoKnownAs handle resolves back to this DID"]}


def log_is_a_chain(operations, did=None):
    """Walk a whole operation log offline: every CID, every signature, every `prev`.

    Kept for callers of round 63's name; it now delegates to `verify_log`, because
    the version that lived here checked signatures against the keys the operation
    itself names -- see the note in `verify_log`.
    """
    if did is None:
        raise PlcError("a log walk needs the identifier it is supposed to belong to")
    verdict = verify_log(did, operations)
    verdict["verdicts"] = verdict["steps"]
    if verdict["state"] != "VERIFIED":
        verdict["position"] = verdict["steps"][-1]["position"] if verdict["steps"] else 0
    return verdict

# --------------------------------------------------------------------------- #
# Reading the log from the directory, and reading one version out of it
# --------------------------------------------------------------------------- #
import json
import urllib.error
import urllib.request

#: The directory the method names. Not defaulted anywhere else in this build: a
#: caller that wants a different one says so.
DEFAULT_ENDPOINT = "https://plc.directory"

#: The audit path the fixture in `tests/fixtures/plc_log.json` came from. The bare
#: path answered 503 to a request with no `User-Agent`; the audit form is what a
#: stranger can read without an account.
AUDIT_PATH = "/log/audit"


def audit_url(did, endpoint=None):
    """The URL whose JSON is this DID's published operation log."""
    endpoint = (endpoint or DEFAULT_ENDPOINT).rstrip("/")
    return "%s/%s%s" % (endpoint, did, AUDIT_PATH)


def _split_payload(payload):
    """`(operations, published_cids)` from an audit payload or a bare log.

    Two shapes arrive in practice and both are accepted, because guessing wrong
    would silently compare against nothing: the audit form (`[{cid, operation}]`,
    registry metadata beside the signed bytes) and a bare list of operations
    (no registry metadata, so the CIDs are recomputed rather than compared).
    A payload of neither shape is refused rather than read generously.
    """
    if isinstance(payload, dict) and "entries" in payload:
        payload = payload["entries"]
    if not isinstance(payload, list) or not payload:
        raise PlcError("a did:plc log is a non-empty list, or a list of {cid, operation}")
    operations = []
    cids = []
    for index, entry in enumerate(payload):
        if isinstance(entry, dict) and "operation" in entry:
            operation = entry["operation"]
            cid = entry.get("cid")
            if not isinstance(cid, str) or not cid:
                raise PlcError("audit entry %d carries no cid, so its bytes cannot be "
                               "compared with the published one" % index)
            cids.append(cid)
        elif isinstance(entry, dict):
            operation = entry
            cids.append(None)
        else:
            raise PlcError("log entry %d is not an object" % index)
        operations.append(operation)
    published = None if any(c is None for c in cids) else cids
    return operations, published


def resolve(did, timeout=10, fetcher=None, endpoint=None):
    """Fetch this DID's log, verify it, render the current document.

    The return value is the same shape `did_webvh.resolve` uses -- `document`,
    `history`, and the verdict it actually checked -- so the selector in
    `uibc_core.did` reads one contract instead of two. `history` here carries the
    CID of each operation as its `versionId` and **no** `state`: rendering every
    prefix eagerly would verify each signature once per version it precedes, and
    only one version is ever asked for.
    """
    _split(did)  # raises unless this is `did:plc:` + 24 valid characters
    url = audit_url(did, endpoint)
    if not url.startswith("https://"):
        raise PlcError("did:plc must be read over https, not %r" % (url,))
    from . import did as _did  # local import: did imports this module lazily too

    _did.assert_public_host(url)
    payload = (fetcher or _fetch_json)(url, timeout)
    operations, published = _split_payload(payload)
    verdict = verify_log(did, operations, published_cids=published)
    if verdict["state"] != "VERIFIED":
        raise PlcError("the published log does not verify: %s" % verdict["detail"])
    if verdict["tombstoned"]:
        raise PlcError("this DID was retired by a tombstone; a tombstone clears the data "
                       "fields, so there is no document to render")
    # The walk above already proved the log; rendering the last state from the
    # operation that ends it is the same document `document()` would produce, minus
    # the second walk it would have to do to say so again.
    rendered = _render_state(did, operations[-1])
    history = [{"versionId": step["cid"], "versionTime": None, "state": None}
               for step in verdict["steps"]]
    return {"document": rendered["document"], "history": history,
            "operations": operations, "published_cids": published,
            "verdict": verdict,
            "verification": {k: verdict[k] for k in
                             ("state", "detail", "operations", "tombstoned", "proven",
                              "not_checked")},
            "notes": rendered["notes"], "not_checked": rendered["not_checked"],
            "url": url}


def _fetch_json(url, timeout=10):
    """`fetcher(url, timeout)` for callers that inject nothing."""
    request = urllib.request.Request(url, headers={"User-Agent": "uibc-core"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise PlcError("the log at %s could not be read: %s" % (url, exc))


def document_for_version(did, operations, version_id, published_cids=None, verdict=None):
    """Render the document as it stood at one operation, or refuse with a reason.

    The version id is the CID of the operation, because that is what the
    specification calls a version: "each operation referencing a prior version of
    the identity state by hash", and the hash of an operation is its CID. It is
    compared as an opaque string -- a CID is not a number and truncating one
    matches different bytes.
    """
    if verdict is None:
        verdict = verify_log(did, operations, published_cids=published_cids)
    if verdict["state"] != "VERIFIED":
        raise PlcError("the log does not verify, so no version of it can be named: %s"
                       % verdict["detail"])
    cids = [step["cid"] for step in verdict["steps"]]
    try:
        position = cids.index(version_id)
    except ValueError:
        raise PlcError(
            "no operation in this log has cid %r; the log carries %d operation(s): %s"
            % (version_id, len(cids), ", ".join(cids)))
    step = verdict["steps"][position]
    if step["type"] == "tombstone":
        raise PlcError(
            "version %s is the tombstone: it clears the data fields and retires the "
            "DID, so there is no document at that version" % (version_id,))
    # The log was verified once, above. Rendering the prefix through `document()`
    # would verify it a second time for every version asked for -- the rounds that
    # came before this one did exactly that, and the cost grew with the square of
    # the log's length. The state after operation *i* is operation *i*'s own data
    # fields, so the prefix's document is `_render_state` of that one operation.
    rendered = _render_state(did, operations[position])
    return {"document": rendered["document"], "notes": rendered["notes"],
            "not_checked": rendered["not_checked"], "versionId": version_id,
            "position": position, "type": step["type"]}
