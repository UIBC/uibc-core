"""DID support for uibc-core: `did:key` (offline) and the two HTTPS methods
`did:web` and `did:wba`, plus the seven China-registry methods in
`uibc_core.did_cn`.

Two groups, two rules
---------------------
`did:key` and `did:web` are resolved here: `did:key` needs no network at all,
`did:web` resolves to a document the controller publishes under their own
domain, so a third party can check our binding without trusting us.

The China-registry methods (`did:cn`, `did:ioa`, `did:cndid`, `did:ctid`,
`did:oan`, `did:cndomain`) live in `did_cn.py`. Their specifications are public
(see `docs/spec-sources/did-cn-specs.md` for URLs and byte counts, fetched
2026-11-24), which is why the earlier "no published specification" note in this
module is gone rather than softened -- a stale negative is still a false claim.
Each of them is supported at the level its own text allows: identifier ABNF
always, registry resolution only when the caller names the endpoint, and no
guessed default URL anywhere.

`did:wba` (ANP, `agentnetworkprotocol.com/zh/specs/did-method.html`) shares
`did:web`'s transport because its published read rule is the same shape:
replace `:` with `/` in the method-specific id, prepend `https://`, add
`/.well-known` when there is no path, append `/did.json`. Two differences are
refused rather than smoothed over:

  * the `e1_` path profile requires the DID document's top-level `proof` to
    verify as `DataIntegrityProof` + `eddsa-jcs-2022`. This build has no JCS
    canonicalisation, so it cannot verify that proof; a document without one
    is a DIDError, and a document with one is returned but the adapter stops
    at INCONCLUSIVE instead of claiming VERIFIED.
  * nothing here re-signs or writes; did:wba is read-only, like did:web.

Scope of this module
--------------------
Enough to (1) bind a UIBC agent identity to a DID and (2) verify an Ed25519
UIBC seal against the key the DID document publishes. It is not a general
DID resolver: no key rotation history, no deactivation, no JSON-LD
canonicalisation of arbitrary documents.
"""

import base64
import datetime
import hashlib
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

from . import signing

__all__ = [
    "DIDError",
    "UnsupportedMethod",
    "parse",
    "did_web_url",
    "split_did_url",
    "did_url",
    "did_web_response",
    "DOCUMENT_CONTENT_TYPES",
    "document_content_type_problem",
    "jsonld_context_problem",
    "DID_JSONLD_CONTEXT",
    "JSONLD_CONTENT_TYPE",
    "resolve_with_metadata",
    "DIDResolutionResult",
    "DID_RESOLUTION_ERRORS",
    "JUDGED_DOCUMENT_METADATA",
    "equivalent_ids",
    "canonical_id",
    "document_metadata_problem",
    "RESOLVE_REPRESENTATIONS",
    "DidURL",
    "DID_URL_PARAMETERS",
    "service_for_url",
    "also_known_as",
    "alias_reciprocated",
    "resolve_method_id",
    "verification_method_ids",
    "RELATIONSHIPS",
    "relationship_methods",
    "document_controllers",
    "verification_method_owner",
    "services",
    "service_endpoints",
    "did_wba_url",
    "did_webvh_url",
    "resolve",
    "did_key_document",
    "did_key_from_ed25519",
    "document_ed25519_key",
    "resolve_ed25519_key",
    "verify_seal_with_did",
    "SUPPORTED_METHODS",
]

SUPPORTED_METHODS = ("key", "web", "jwk", "peer", "wba", "webvh", "pkh")

# did:method:specific-id  (specific-id is intentionally loose: each method has
# its own grammar and we validate per method below)
_DID_RE = re.compile(r"^did:([a-z0-9]+):([^:\s]+(?::[^:\s]+)*)$")

# multibase + multicodec prefix for an Ed25519 public key: 0xed 0x01
_ED25519_MULTICODEC = b"\xed\x01"
# multicodec prefix for an X25519 public key: 0xec 0x01 (did:peer E elements)
_X25519_MULTICODEC = b"\xec\x01"
# secp256k1-pub (0xe7) and p256-pub (0x1200, whose varint is 0x80 0x24): the two
# curves did:plc rotation keys use, and the two a did:key string most often
# carries outside the Ed25519 world. The method specification's table fixes the
# byte lengths -- 33 compressed bytes for both -- and a length that does not
# match MUST be refused rather than guessed at.
_SECP256K1_MULTICODEC = b"\xe7\x01"
_P256_MULTICODEC = b"\x80\x24"
# p384-pub (0x1201): 49 bytes, because a compressed P-384 point is a 1-byte prefix
# plus 48 bytes of x. Accepted since round 67 -- but only after the point is put
# back on the curve in uibc_core.p384, which is what a length check alone is not.
_P384_MULTICODEC = b"\x81\x24"

KEY_TYPES = {
    _ED25519_MULTICODEC: ("ed25519", 32, "Ed25519VerificationKey2020",
                          ("authentication", "assertionMethod")),
    _SECP256K1_MULTICODEC: ("secp256k1", 33, "Multikey",
                            ("authentication", "assertionMethod")),
    _P256_MULTICODEC: ("p256", 33, "Multikey", ("authentication", "assertionMethod")),
    _P384_MULTICODEC: ("p384", 49, "Multikey", ("authentication", "assertionMethod")),
    _X25519_MULTICODEC: ("x25519", 32, "Multikey", ("keyAgreement",)),
}
"""The did:key types this build derives documents for, by multicodec prefix.

The three with `authentication`/`assertionMethod` are the ones a signature can be
checked against; `x25519` is a key-agreement key and is given `keyAgreement` only,
because claiming authentication for a key no signature can be made under would be
a relationship the document cannot back. p384 is accepted, and its compressed
point is decoded and re-placed on secp384r1 before any document is built: a
49-byte blob is not a key just because it is 49 bytes long."""
_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class DIDError(ValueError):
    """Malformed DID or malformed DID document."""


class UnsupportedMethod(DIDError):
    """Method is well-formed but this module refuses to guess its rule."""


class NotSelfResolving(DIDError):
    """Well-formed, but the document cannot be derived from the identifier alone.

    The distinction is the whole point: a `did:peer:3` is not a malformed DID, it
    is a DID whose document lives with the counterparty. Reporting it as INVALID
    would be the third instance of the same collapse this project keeps catching.
    """


# --------------------------------------------------------------------------- #
# DID parsing
# --------------------------------------------------------------------------- #
def parse(did):
    """Split a DID into (method, method_specific_id) after validating its shape."""
    if not isinstance(did, str):
        raise DIDError("DID must be a string")
    m = _DID_RE.match(did)
    if not m:
        raise DIDError("not a DID: %r" % (did,))
    return m.group(1), m.group(2)


#: JWK members that only exist in a *private* key. A did:jwk that carries any of
#: them is not a public identifier -- it is a key leak, and refusing it is the
#: whole point of checking. `k` is listed because symmetric keys have no public
#: half at all, so nothing in a DID document could be verified with it.
_JWK_PRIVATE_MEMBERS = ("d", "p", "q", "dp", "dq", "qi", "oth", "k")

#: A did:jwk bigger than this is not a plausible identifier; it is either a
#: mistake or an attempt to make a resolver do work it did not agree to.
_MAX_JWK_BYTES = 4096


def did_jwk_document(did):
    """Build the document for `did:jwk` from the identifier alone -- no network.

    `did:jwk:<base64url(JWK)>` puts the key in the identifier, so "resolution" is
    decoding, not fetching. Two refusals matter:

    1. **Private key material.** Members like `d`/`p`/`q`/`k` never belong in an
       identifier. If present we refuse instead of silently publishing them in a
       document -- a resolver is the last place that should launder a key leak.
    2. **Size.** The JWK is capped so an over-long string cannot turn a local
       decode into an unbounded workspace.

    Nothing here claims the key is *controlled* by anyone: the document is the
    identifier, so the binding is arithmetic, not a registry statement. That is
    why this method can reach VERIFIED while the registry methods cannot.
    """
    method, ident = parse(did)
    if method != "jwk":
        raise UnsupportedMethod("did_jwk_document() only accepts did:jwk, got did:%s" % method)
    if not ident:
        raise DIDError("did:jwk has an empty JWK segment")
    blob = _b64url_decode(ident)
    if len(blob) > _MAX_JWK_BYTES:
        raise DIDError("did:jwk JWK is %d bytes, over the %d-byte cap"
                       % (len(blob), _MAX_JWK_BYTES))
    try:
        jwk = json.loads(blob.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise DIDError("did:jwk segment is not a UTF-8 JSON object: %s" % (exc,)) from None
    if not isinstance(jwk, dict):
        raise DIDError("did:jwk segment must decode to a JSON object")
    if not isinstance(jwk.get("kty"), str) or not jwk.get("kty"):
        raise DIDError("did:jwk JWK has no 'kty' member")
    leaked = sorted(k for k in _JWK_PRIVATE_MEMBERS if k in jwk)
    if leaked:
        raise DIDError("did:jwk carries private key members %s; a DID is a public "
                       "identifier and must never be built from a private key"
                       % ", ".join(leaked))
    # Round 68: a `kty` and no private members is not yet a key. The coordinates
    # have to be a point, and the width has to be the width the curve names -- the
    # test that proved this used two identical 32-byte blobs as a P-256 key and
    # got a verification method back.
    from . import jwk_curves  # local import: jwk_curves imports this module's DIDError
    jwk_curves.validate(jwk)
    return {
        "@context": ["https://www.w3.org/ns/did/v1"],
        "id": did,
        "verificationMethod": [{
            "id": did + "#0",
            "type": "JsonWebKey2020",
            "controller": did,
            "publicKeyJwk": jwk,
        }],
    }



#: DID Core v1.0: "did-url = did path-abempty [ "?" query ] [ "#" fragment ]". This
#: build resolves a bare DID plus an optional fragment; a path or a query is refused
#: rather than guessed at, because both change *which* resource is being named.
_FRAGMENT_FORBIDDEN = set(' \t\n\r\f\v"<>\\^`{|}')


def split_did_url(text):
    """Split `did:...#frag` into (base DID, fragment or None), refusing the rest.

    Before this round `_DID_RE` accepted `#` inside the method-specific id, so
    `did:web:example.com#key-1` parsed with `example.com#key-1` as the *host* and
    `did_web_url()` built `https://example.com#key-1/.well-known/did.json` -- a fragment
    fused into a hostname. A DID URL is a valid name (DID Core gives it an ABNF), so the
    fix is to separate it, not to refuse the whole form.
    """
    if not isinstance(text, str):
        raise DIDError("a DID URL is a string")
    base, _, fragment = text.partition("#")
    if "?" in base:
        raise DIDError("a DID URL with a query (%r) is not something this splitter "
                       "returns: it would silently drop the parameters. Use "
                       "did_url() to read them" % (text,))
    if "/" in base:
        raise DIDError("a DID URL with a path (%r) is not something this splitter "
                       "returns: it would silently drop the path. Use did_url() to "
                       "read it" % (text,))
    parse(base)
    if text.count("#") > 1:
        raise DIDError("a DID URL carries at most one fragment: %r" % (text,))
    if fragment:
        bad = [c for c in fragment if c in _FRAGMENT_FORBIDDEN]
        if bad:
            raise DIDError("the fragment %r carries %r, which is not allowed in a "
                           "fragment" % (fragment, bad[0]))
    if text.endswith("#"):
        raise DIDError("the fragment in %r is empty" % (text,))
    return base, (fragment or None)


#: The DID parameters DID Core v1.0 registers in 3.2.1, and what each value must be.
DID_URL_PARAMETERS = ("service", "relativeRef", "versionId", "versionTime", "hl")

# RFC3986: pchar = unreserved / pct-encoded / sub-delims / ":" / "@". The percent
# sign is handled separately so a bare "%" is refused instead of read as a literal.
_PATH_CHARS = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    "-._~!$&'()*+,;=:@"
)
_QUERY_NAME_CHARS = _PATH_CHARS - frozenset("&=")
_QUERY_VALUE_CHARS = (_PATH_CHARS - frozenset("&")) | frozenset("/?")
# Characters no URI component may carry literally: RFC3986 2.2 reserves them,
# and a URI is ASCII (non-ASCII has to be percent-encoded, not dropped in).
_URI_BAD_RAW = frozenset(' \t\n\r\f\v"<>\\^`{|}#') | frozenset(
    chr(code) for code in range(0x20)
)
_HEX = frozenset("0123456789ABCDEFabcdef")

_XSD_DATETIME_UTC = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z$"
)
_SCHEME_PREFIX = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")


def _check_component(text, where, allowed):
    """Refuse what a URI component cannot hold literally, and incomplete escapes.

    A percent sign that is not followed by two hex digits is the case that matters
    most: `%zz` is not an escape, it is three characters that will be handed to
    somebody else's decoder, and `%2` is a truncated one.
    """
    i = 0
    length = len(text)
    while i < length:
        char = text[i]
        if char == "%":
            escape = text[i + 1:i + 3]
            if len(escape) != 2 or escape[0] not in _HEX or escape[1] not in _HEX:
                raise DIDError("%s carries %r, which is not a percent-encoded octet"
                               % (where, text[i:i + 3]))
            i += 3
            continue
        if ord(char) > 127:
            raise DIDError("%s carries %r, which is not ASCII: a URI must percent-"
                           "encode it, not carry it" % (where, char))
        if char in _URI_BAD_RAW or char not in allowed:
            raise DIDError("%s carries %r, which is not allowed there"
                           % (where, char))
        i += 1
    return text


def _pct_decode(value):
    """Decode the percent-escapes a DID parameter value carries.

    A service id may contain `#`, which in a URI must be written `%23`; comparing
    the raw text against the document would then report a service that exists as
    missing. The value is already known to be ASCII with well-formed escapes.
    """
    out = bytearray()
    i = 0
    while i < len(value):
        if value[i] == "%":
            out.append(int(value[i + 1:i + 3], 16))
            i += 3
            continue
        out.append(ord(value[i]))
        i += 1
    return out.decode("utf-8", "strict")


def _check_xsd_datetime_utc(value, name, what="parameter"):
    """`versionTime` MUST be a UTC-normalised XML datetime without sub-seconds.

    The metadata timestamps (`created`, `updated`, `nextUpdate`) use the same sentence
    in 7.1.3, so they go through here with `what="property"` rather than a second copy
    of the rule that could drift from this one.
    """
    match = _XSD_DATETIME_UTC.match(value)
    if not match:
        raise DIDError("the %s %s (%r) is not a UTC XML datetime: DID Core "
                       "requires a value normalised to UTC 00:00:00 with no sub-"
                       "second precision, e.g. 2020-12-20T19:17:47Z"
                       % (name, what, value))
    year, month, day, hour, minute, second = (int(part) for part in match.groups())
    try:
        datetime.date(year, month, day)
    except ValueError:
        raise DIDError("the %s %s (%r) names a date that does not exist"
                       % (name, what, value))
    # xs:dateTime allows 24:00:00 as the end of a day, and 60 seconds for a leap
    # second. Both are legal there, so refusing them would be a false refusal.
    if hour > 24 or minute > 59 or second > 60 or (hour == 24 and (minute or second)):
        raise DIDError("the %s parameter (%r) names a time of day that does not exist"
                       % (name, value))


def _check_relative_ref(value):
    """`relativeRef` is a relative reference (RFC3986 4.2), with escapes spelled out."""
    if not value:
        raise DIDError("the relativeRef parameter is empty: it must name a resource "
                       "at the service endpoint")
    if _SCHEME_PREFIX.match(value):
        raise DIDError("the relativeRef parameter (%r) carries a scheme: it must be "
                       "relative, because the service endpoint supplies the rest"
                       % (value,))
    if value.startswith("//"):
        raise DIDError("the relativeRef parameter (%r) is a network-path reference: "
                       "it carries a host, which a relative reference does not"
                       % (value,))
    for segment in value.replace("?", "/").split("/"):
        _check_component(segment, "the relativeRef parameter", _PATH_CHARS)


def _check_parameter(name, value):
    """Apply the value rule DID Core 3.2.1 fixes for each registered parameter."""
    if not value:
        raise DIDError("the %s parameter is empty: DID parameters are name=value "
                       "pairs" % (name,))
    if name not in DID_URL_PARAMETERS:
        # Unregistered parameters are read and returned, not refused: 3.2.1 says
        # method specifications add their own, and "Support for all DID Parameters
        # is OPTIONAL". Still, the value has to be a URI-safe ASCII string.
        _check_component(value, "the %s parameter" % (name,), _QUERY_VALUE_CHARS)
        return
    if name == "relativeRef":
        _check_relative_ref(value)
        return
    if name == "versionTime":
        _check_xsd_datetime_utc(value, name)
        return
    # service, versionId, hl: "MUST be an ASCII string".
    _check_component(value, "the %s parameter" % (name,), _QUERY_VALUE_CHARS)
    if name == "service":
        decoded = _pct_decode(value)
        if _SCHEME_PREFIX.match(decoded) and not decoded.startswith("did:"):
            raise DIDError("the service parameter (%r) is an absolute URI: it "
                           "identifies a service by its id in this document, not by "
                           "an address" % (decoded,))


class DidURL:
    """One reading of a DID URL, with every ABNF part kept separate.

    `did-url = did path-abempty [ "?" query ] [ "#" fragment ]`. The parts are not
    interchangeable: the path names a resource under a service, the query carries
    DID parameters that change *which* resource is named, and the fragment selects
    something inside the DID document.
    """

    __slots__ = ("did", "path", "segments", "parameters", "repeated", "fragment")

    def __init__(self, did, path, segments, parameters, repeated, fragment):
        self.did = did
        self.path = path
        self.segments = segments
        self.parameters = parameters
        self.repeated = repeated
        self.fragment = fragment

    def get(self, name, default=None):
        return self.parameters.get(name, default)

    def __eq__(self, other):
        if not isinstance(other, DidURL):
            return NotImplemented
        return (self.did, self.path, self.parameters, self.fragment) == (
            other.did, other.path, other.parameters, other.fragment)

    def __hash__(self):
        return hash((self.did, self.path, tuple(sorted(self.parameters.items())),
                     self.fragment))

    def __repr__(self):
        return "DidURL(did=%r, path=%r, parameters=%r, fragment=%r)" % (
            self.did, self.path, self.parameters, self.fragment)


def did_url(text):
    """Read a DID URL into its four parts, refusing what the ABNF forbids.

    Before this round a DID URL with a path or a query was refused whole, and a
    `#svc/path` fragment was accepted -- so the one form that carries a service
    address (`?service=files&relativeRef=/resume.pdf`) could not be read at all,
    while a fragment that is not a DID Core fragment was read without complaint.
    """
    if isinstance(text, DidURL):
        return text
    if not isinstance(text, str):
        raise DIDError("a DID URL is a string")
    head, marker, fragment = text.partition("#")
    if fragment and "#" in fragment:
        raise DIDError("a DID URL carries at most one fragment: %r" % (text,))
    if marker and not fragment:
        raise DIDError("the fragment in %r is empty" % (text,))
    if fragment:
        bad = [c for c in fragment if c in _FRAGMENT_FORBIDDEN]
        if bad:
            raise DIDError("the fragment %r carries %r, which is not allowed in a "
                           "fragment" % (fragment, bad[0]))
    if "?" in head:
        head, _, query = head.partition("?")
    else:
        query = None
    if "/" in head:
        base, _, rest = head.partition("/")
        path = "/" + rest
    else:
        base, path = head, ""
    parse(base)
    segments = ()
    if path:
        if "//" in path:
            raise DIDError("the path in %r carries an empty segment: path-abempty "
                           "allows one slash per segment boundary, not two"
                           % (text,))
        for segment in path[1:].split("/"):
            _check_component(segment, "the path in %r" % (text,), _PATH_CHARS)
        segments = tuple(path[1:].split("/"))
    parameters = {}
    repeated = []
    if query is not None:
        if not query:
            raise DIDError("the query in %r is empty: a bare '?' names no parameter"
                           % (text,))
        for item in query.split("&"):
            if not item:
                raise DIDError("the query in %r carries an empty parameter: '&&' or "
                               "a trailing '&' names nothing" % (text,))
            name, sep, value = item.partition("=")
            if not sep:
                raise DIDError("the parameter %r in %r is not a name=value pair"
                               % (item, text))
            _check_component(name, "the parameter name in %r" % (text,),
                             _QUERY_NAME_CHARS)
            _check_parameter(name, value)
            if name in parameters:
                # DID Core does not forbid a repeated name, and this build will not
                # invent a refusal. It also will not pretend the two agree: the
                # caller is told, and keeps the first reading.
                if name not in repeated:
                    repeated.append(name)
                continue
            parameters[name] = value
    return DidURL(base, path, segments, parameters, tuple(repeated),
                  fragment or None)


def service_for_url(document, url):
    """The service a `?service=` DID URL selects, checked against the document.

    DID Core 3.2.1: the `service` parameter "Identifies a service from the DID
    document by service ID". If `relativeRef` is present it names a resource "at a
    service endpoint, which is selected ... by using the service parameter" -- so
    a relativeRef without a service names nothing.
    """
    parts = did_url(url)
    if "service" not in parts.parameters:
        if "relativeRef" in parts.parameters:
            raise DIDError("the DID URL %r carries relativeRef but no service: the "
                           "reference has to be resolved against a service endpoint"
                           % (parts,))
        raise DIDError("the DID URL %r carries no service parameter: it does not "
                       "select a service" % (parts,))
    if "relativeRef" in parts.parameters and parts.parameters["service"] == "":
        raise DIDError("the service parameter is empty")
    subject = document.get("id") if isinstance(document, dict) else None
    if not isinstance(subject, str):
        raise DIDError("DID document has no string id")
    wanted = _pct_decode(parts.parameters["service"])
    if wanted.startswith("did:"):
        target = wanted
    else:
        target = subject + "#" + wanted.lstrip("#")
    for service in services(document):
        if service["id"] == target:
            return service
    raise DIDError("the service parameter names %r, and this document has no service "
                   "with that id (it has %s)"
                   % (wanted, [s["id"] for s in services(document)] or "none"))


def _uri_problem_in(value):
    """Why this string is not a URI conforming to RFC3986, or None when it is."""
    if not isinstance(value, str):
        return "is %r, not a string" % (type(value).__name__,)
    if not value:
        return "is empty"
    if not value.isascii():
        return "carries a non-ASCII character: a URI percent-encodes those"
    if any(char in _URI_BAD_RAW for char in value) or " " in value:
        return "carries a character a URI may not hold literally"
    parts = urllib.parse.urlsplit(value)
    if not parts.scheme:
        # RFC3986 URI = scheme ":" hier-part ...; a bare name has no scheme and is a
        # relative reference, which is not a URI.
        return "carries no scheme: a relative reference is not a URI"
    if not re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*$", parts.scheme):
        return "has the malformed scheme %r" % (parts.scheme,)
    if "%" in value:
        i = 0
        while i < len(value):
            if value[i] == "%":
                escape = value[i + 1:i + 3]
                if len(escape) != 2 or escape[0] not in _HEX or escape[1] not in _HEX:
                    return "carries %r, which is not a percent-encoded octet" % (
                        value[i:i + 3],)
                i += 3
                continue
            i += 1
    return None


def also_known_as(document):
    """The identifiers this document says its subject is also known by.

    DID Core 5.1.3: the property is OPTIONAL, and "If present, the value MUST be a
    set where each item in the set is a URI conforming to [RFC3986]". Note the
    difference from `controller`: there the value may be "a string or a set of
    strings", here only a set -- so a bare string is refused, which is the shape
    most implementations quietly accept.

    Nothing here decides equivalence. 5.1.3: "the presence of an alsoKnownAs
    assertion does not prove that this assertion is true", and 9.14: these values
    "can not be trusted without performing verification steps outside of the
    governing DID method". This returns what the document *claims*.
    """
    if not isinstance(document, dict):
        raise DIDError("DID document must be an object")
    if "alsoKnownAs" not in document:
        return ()
    claimed = document["alsoKnownAs"]
    if isinstance(claimed, str):
        raise DIDError("alsoKnownAs is %r: DID Core 5.1.3 requires a set of URIs, and "
                       "a single string is not a set (unlike controller, which may be "
                       "one string)" % (claimed,))
    if not isinstance(claimed, list):
        raise DIDError("alsoKnownAs is a %s, and 5.1.3 requires a set of URIs"
                       % (type(claimed).__name__,))
    subject = document.get("id")
    uris = []
    for item in claimed:
        problem = _uri_problem_in(item)
        if problem:
            raise DIDError("an alsoKnownAs entry %s (%r)" % (problem, item))
        if isinstance(subject, str) and item == subject:
            raise DIDError("alsoKnownAs names the document's own id %r: 5.1.3 is a "
                           "statement that the subject is identified by *other* "
                           "identifiers" % (subject,))
        if item in uris:
            raise DIDError("alsoKnownAs names %r twice: a set does not carry the same "
                           "item twice" % (item,))
        uris.append(item)
    return tuple(uris)


def alias_reciprocated(document, other):
    """Whether two documents each name the other, and what that does and does not mean.

    5.1.3: "Applications might choose to consider two identifiers related by
    alsoKnownAs to be equivalent if the alsoKnownAs relationship is reciprocated in
    the reverse direction. It is best practice not to consider them equivalent in
    the absence of this inverse relationship."

    So this answers one narrow question -- is the claim mutual? -- and refuses to
    answer the wider one. The return value says so in its own field: `equivalent`
    is deliberately absent, because a mutual claim between two documents this build
    did not authenticate is still just two documents agreeing with each other.
    """
    if not isinstance(document, dict) or not isinstance(other, dict):
        raise DIDError("both sides must be DID documents")
    first, second = document.get("id"), other.get("id")
    if not isinstance(first, str) or not isinstance(second, str):
        raise DIDError("both documents must carry a string id")
    forward = second in also_known_as(document)
    backward = first in also_known_as(other)
    return {
        "forward": forward,
        "backward": backward,
        "reciprocated": forward and backward,
        "first": first,
        "second": second,
        "equivalent": None,
        "note": ("a mutual claim: 5.1.3 says the presence of an alsoKnownAs assertion "
                 "does not prove it is true, so this is what two documents claim, "
                 "not what is established"),
    }


def verification_method_ids(document):
    """The verification method ids a document declares, with relative ones resolved.

    DID Core: "If the id property ... is a relative URI, it is resolved against the
    document's id". `#key-1` in a document whose id is `did:web:example.com` means
    `did:web:example.com#key-1` -- and callers comparing a seal's `kid` against the
    literal string `#key-1` would call a good seal wrong.
    """
    if not isinstance(document, dict):
        raise DIDError("DID document must be an object")
    subject = document.get("id")
    if not isinstance(subject, str):
        raise DIDError("DID document has no string id")
    methods = document.get("verificationMethod")
    if isinstance(methods, dict):
        methods = [methods]
    if not isinstance(methods, list):
        return []
    ids = []
    for method in methods:
        if not isinstance(method, dict):
            continue
        kid = method.get("id")
        if not isinstance(kid, str) or not kid:
            continue
        ids.append(resolve_method_id(subject, kid))
    return ids


def resolve_method_id(subject, kid):
    """`#key-1` -> `did:...#key-1`; an absolute id is returned as written."""
    if not isinstance(kid, str) or not kid:
        raise DIDError("a verification method id is a non-empty string")
    if kid.startswith("#"):
        return subject + kid
    return kid


def _https_did_url(did, expected):
    base, fragment = split_did_url(did)
    if fragment is not None:
        raise DIDError("a DID URL with a fragment (%r) identifies a key inside a "
                       "document, not a document to fetch" % (did,))
    method, ident = parse(base)
    if method != expected:
        raise UnsupportedMethod("this URL builder only accepts did:%s, got did:%s"
                                % (expected, method))
    segments = ident.split(":")
    host = segments[0].replace("%3A", ":").replace("%3a", ":")
    if not host:
        raise DIDError("did:%s has an empty host" % method)
    if len(segments) == 1:
        return "https://%s/.well-known/did.json" % host
    return "https://%s/%s/did.json" % (host, "/".join(segments[1:]))


def did_web_url(did):
    """Return the HTTPS URL where a `did:web` document must be published.

    did:web:example.com          -> https://example.com/.well-known/did.json
    did:web:example.com:user:al  -> https://example.com/user/al/did.json
    did:web:example.com%3A8443   -> https://example.com:8443/.well-known/did.json
    """
    return _https_did_url(did, "web")


def did_wba_url(did):
    """Return the HTTPS URL where a `did:wba` document must be published.

    Same rule as did:web, quoted from the ANP specification section 2.5.2:
    `did:wba:example.com` -> https://example.com/.well-known/did.json,
    `did:wba:example.com:user:alice` -> https://example.com/user/alice/did.json,
    and a percent-encoded port is decoded before the URL is built.
    """
    return _https_did_url(did, "wba")


# --------------------------------------------------------------------------- #
# Encoding helpers (stdlib only)
# --------------------------------------------------------------------------- #
def _b58decode(text):
    number = 0
    for char in text:
        index = _B58_ALPHABET.find(char)
        if index < 0:
            raise DIDError("invalid base58 character: %r" % (char,))
        number = number * 58 + index
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big") if number else b""
    # leading '1's are leading zero bytes
    pad = len(text) - len(text.lstrip("1"))
    return b"\x00" * pad + raw


def _b58encode(raw):
    number = int.from_bytes(raw, "big")
    out = ""
    while number:
        number, remainder = divmod(number, 58)
        out = _B58_ALPHABET[remainder] + out
    pad = len(raw) - len(raw.lstrip(b"\x00"))
    return "1" * pad + (out or "")


def _b64url_decode(text):
    if not isinstance(text, str) or not text:
        raise DIDError("empty base64url value")
    padding = "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text + padding)
    except (ValueError, TypeError) as exc:
        raise DIDError("invalid base64url value: %s" % (exc,)) from None


def _multibase_decode(value):
    """Decode a multibase string, returning (multicodec_prefix, raw_key)."""
    if not isinstance(value, str) or len(value) < 2:
        raise DIDError("invalid multibase value")
    prefix, body = value[0], value[1:]
    if prefix == "z":
        raw = _b58decode(body)
    elif prefix == "u":
        raw = _b64url_decode(body)
    else:
        raise DIDError("unsupported multibase prefix: %r" % (prefix,))
    return raw[:2], raw[2:]


# --------------------------------------------------------------------------- #
# Resolution
# --------------------------------------------------------------------------- #
def did_key_from_raw(prefix, raw, did=None):
    """Return the `did:key` string for a multicodec prefix and its public-key bytes."""
    if prefix not in KEY_TYPES:
        raise DIDError("unknown did:key multicodec prefix %s" % prefix.hex())
    expected = KEY_TYPES[prefix][1]
    if not isinstance(raw, (bytes, bytearray)) or len(raw) != expected:
        raise DIDError("did:key type %s carries %d bytes, got %r"
                       % (KEY_TYPES[prefix][0], expected, len(raw) if raw is not None else None))
    return did or ("did:key:z" + _b58encode(prefix + bytes(raw)))


def did_key_from_ed25519(public_key):
    """Return the `did:key` DID for a 32-byte Ed25519 public key."""
    return did_key_from_raw(_ED25519_MULTICODEC, public_key)


def did_key_document(public_key, did=None):
    """Build the W3C DID document for a did:key (Ed25519). Kept for callers."""
    return did_key_document_for(_ED25519_MULTICODEC, bytes(public_key), did)


def did_key_document_for(prefix, raw, did=None):
    """Derive the DID document for a did:key string, offline, from the bytes alone.

    `Multikey` with `publicKeyMultibase` is the form the ecosystem publishes for
    secp256k1 and P-256 -- a secp256k1 rotation key of the public atproto log used
    as this round's fixture appears in the directory's document exactly that way
    -- while Ed25519 keeps `Ed25519VerificationKey2020`, the form this build has
    emitted since the first did:key test.
    """
    if did is not None:
        # A caller may pass the DID it read from a document; if the bytes disagree
        # with that string the document would name a key it does not carry.
        expected = did_key_from_raw(prefix, raw)
        if did != expected:
            raise DIDError("the bytes give %s, not the supplied %s" % (expected, did))
    did = did_key_from_raw(prefix, raw, did)
    name, _length, method_type, relationships = KEY_TYPES[prefix]
    if prefix == _P384_MULTICODEC:
        # Length was checked by did_key_from_raw; this is the part a length check
        # cannot do. A refused point means no document, not a document with a key
        # nobody can ever use.
        from . import p384  # local import: p384 imports this module's DIDError
        p384.decompress(bytes(raw))
    fingerprint = did.split(":")[-1]
    key_id = did + "#" + fingerprint
    if prefix == _ED25519_MULTICODEC:
        context = ["https://www.w3.org/ns/did/v1",
                   "https://w3id.org/security/suites/ed25519-2020/v1"]
    else:
        context = ["https://www.w3.org/ns/did/v1",
                   "https://w3id.org/security/multikey/v1"]
    document = {
        "@context": context,
        "id": did,
        "verificationMethod": [{
            "id": key_id,
            "type": method_type,
            "controller": did,
            "publicKeyMultibase": "z" + _b58encode(prefix + bytes(raw)),
        }],
    }
    for relationship in relationships:
        document[relationship] = [key_id]
    return document


def did_key_curve(did):
    """Return (curve name, raw public-key bytes) for a did:key this build handles."""
    method, ident = parse(did)
    if method != "key":
        raise DIDError("not a did:key: %r" % (did,))
    prefix, raw = _multibase_decode(ident)
    if prefix not in KEY_TYPES:
        raise DIDError("unknown did:key multicodec prefix %s" % prefix.hex())
    name, expected, _type, _rel = KEY_TYPES[prefix]
    if len(raw) != expected:
        raise DIDError("did:key type %s carries %d bytes, got %d"
                       % (name, expected, len(raw)))
    return name, raw


def ecdsa_public_key(key):
    """(curve name, cryptography public key) for a secp256k1 or P-256 did:key.

    Accepts `did:key:z...` or the bare multibase `z...`. This is the one place the
    multicodec table is decoded, so did:plc rotation keys and did:key documents
    cannot drift apart.
    """
    from cryptography.hazmat.primitives.asymmetric import ec

    text = key[len("did:key:"):] if isinstance(key, str) and key.startswith("did:key:") else key
    if not isinstance(text, str) or not text.startswith("z"):
        raise DIDError("expected a base58btc multibase key, got %r" % (key,))
    prefix, raw = _multibase_decode(text)
    if prefix == _P256_MULTICODEC:
        return "p256", ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    if prefix == _SECP256K1_MULTICODEC:
        return "secp256k1", ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256K1(), raw)
    if prefix == _P384_MULTICODEC:
        return "p384", ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP384R1(), raw)
    raise DIDError("no ECDSA curve for multicodec prefix %s" % prefix.hex())


MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
"""Cap on a fetched DID document. A DID document is a key and some service
entries; 2 MiB is generous for that and small enough that a hostile or
misconfigured host cannot make the resolver hold an arbitrary amount of memory."""

_DENIED_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost"}


def assert_public_host(url):
    """Refuse a did:web fetch target that is not a public host.

    Three limits, each stated rather than implied:

    * a literal IP that is loopback, private, link-local, multicast, reserved
      or unspecified is refused -- `did:web:127.0.0.1` must not make the
      resolver talk to a service on the caller's own machine;
    * `localhost` and `*.local` names are refused by name, since they resolve
      to the same place without looking like an address;
    * domain names are *not* DNS-resolved here: this function judges the name as
      written, so it stays offline and a test does not depend on a resolver.
      The name is resolved in `_refuse_if_not_global`, which runs on the path
      that is about to open a socket.
    """
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https":
        raise DIDError("did:web must resolve over https, got %r" % (parsed.scheme or ""))
    host = parsed.hostname
    if not host:
        raise DIDError("did:web target has no host: %r" % url)
    host = host.lower()
    if host in _DENIED_HOSTNAMES or host.endswith(".local"):
        raise DIDError("did:web target %r is a local host and is refused" % host)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return  # a domain name; see the third limit above
    if (ip.is_loopback or ip.is_private or ip.is_link_local
            or ip.is_multicast or ip.is_reserved or ip.is_unspecified):
        raise DIDError("did:web target %r is not a public address" % host)


def enforce_size(content_length, body):
    """Refuse a DID document above ``MAX_DOCUMENT_BYTES``.

    Both checks are kept: a declared Content-Length is refused before the body
    is read, and the body is refused after reading one byte past the cap, since
    a host is free to declare nothing or declare a small number and send more.
    """
    if content_length is not None:
        try:
            declared = int(content_length)
        except (TypeError, ValueError):
            declared = None
        if declared is not None and declared > MAX_DOCUMENT_BYTES:
            raise DIDError("did:web document declares %d bytes, over the %d-byte cap"
                           % (declared, MAX_DOCUMENT_BYTES))
    if len(body) > MAX_DOCUMENT_BYTES:
        raise DIDError("did:web document exceeds the %d-byte cap" % MAX_DOCUMENT_BYTES)


def _refuse_if_not_global(host):
    """Resolve ``host`` and refuse it unless every address it answers with is public.

    ``assert_public_host`` judges the *name*: it cannot see that
    ``evil.example`` resolves to ``127.0.0.1``. This is the second chance, and it
    is deliberately split out rather than folded into ``assert_public_host``:

    * it is only called on the path that is about to open a socket, so the
      purely syntactic tests stay offline and deterministic;
    * a name that does not resolve is refused rather than allowed through --
      "we could not look" is not "it is fine".

    What this does *not* claim: the connection itself resolves the name again,
    so a record that changes between this call and the connect (DNS rebinding)
    is not caught here. Narrowing the gap to one syscall is the honest limit of
    a check at this layer; closing it needs the connected peer address, which
    belongs to the transport.
    """
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise DIDError("did:web host %r does not resolve: %s" % (host, exc)) from None
    if not infos:
        raise DIDError("did:web host %r resolves to nothing" % host)
    for info in infos:
        text = str(info[4][0]).split("%")[0]
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            raise DIDError("did:web host %r resolved to %r, which is not an address"
                           % (host, text)) from None
        if (address.is_loopback or address.is_private or address.is_link_local
                or address.is_multicast or address.is_reserved
                or address.is_unspecified or not address.is_global):
            raise DIDError("did:web host %r resolves to the non-public address %s"
                           % (host, address))


class _NoDowngradeRedirect(urllib.request.HTTPRedirectHandler):
    """Follow redirects only when they stay on https and stay public.

    urllib follows redirects by default, including a 302 from https down to
    plain http. For a resolver that is a silent downgrade of the whole
    guarantee: the document would arrive unauthenticated on the wire. A
    downgrade is refused rather than followed, and every hop is re-checked
    against the same host rule as the first request.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = (newurl or "").strip()
        # A Location header may be relative; urllib resolves it against the
        # request URL after this returns, so resolve it here with the same rule
        # before judging scheme and host. Judging the raw value would refuse a
        # legitimate relative hop.
        if target and not urllib.parse.urlsplit(target).scheme:
            base = req.get_full_url() if req is not None else ""
            target = urllib.parse.urljoin(base, target)
        if not target.lower().startswith("https://"):
            raise DIDError("did:web redirect to %r refused: not https" % target)
        assert_public_host(target)
        _refuse_if_not_global(urllib.parse.urlsplit(target).hostname or "")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_json(url, timeout):
    body, content_type, _status = _fetch_bytes(url, timeout)
    return _parse_document(body, content_type, url)


def _fetch_bytes(url, timeout):
    """Fetch a document and return `(body, content_type)` -- the header, not just the body.

    Before this round the transport threw the header away and only the bytes
    survived, so a host answering `200 text/html` -- a soft 404, a login wall, a
    rewritten page -- reached `json.loads` as "document is not JSON". The bytes
    were checked for size and the JSON for syntax; nothing checked that the thing
    arriving was claimed to be a DID document at all.
    """
    assert_public_host(url)
    _refuse_if_not_global(urllib.parse.urlsplit(url).hostname or "")
    request = urllib.request.Request(url, headers={
        "Accept": "application/did+json, application/did+ld+json, application/json",
        "User-Agent": "uibc-core-did/0.1",
    })
    opener = urllib.request.build_opener(_NoDowngradeRedirect())
    with opener.open(request, timeout=timeout) as response:  # nosec B310 - https enforced above
        body = response.read(MAX_DOCUMENT_BYTES + 1)
        enforce_size(response.headers.get("Content-Length"), body)
        content_type = response.headers.get("Content-Type")
        status = response.status
    return body, content_type, status


#: The media types a DID document may arrive as. `application/did+json` is the one
#: DID Core 6.2.1 requires a producer to use; `application/did+ld+json` (E.2) is a
#: JSON serialisation and parses like any other; `application/json` is what most
#: hosts in the wild actually send, and refusing it would refuse documents that are
#: perfectly readable. Everything else -- `text/html` above all -- is refused.
DOCUMENT_CONTENT_TYPES = ("application/did+json", "application/did+ld+json",
                         "application/json")

#: The one `@context` value DID Core names, and the only member of the JSON-LD
#: representation's vocabulary this build can actually check.
DID_JSONLD_CONTEXT = "https://www.w3.org/ns/did/v1"

#: The media type that obliges the `@context` rule (6.3.1) rather than merely
#: allowing it: the same bytes under `application/did+json` are a JSON
#: representation, where `@context` is not required at all.
JSONLD_CONTENT_TYPE = "application/did+ld+json"


def jsonld_context_problem(document):
    """Why this document cannot be the JSON-LD representation, or None if it can.

    DID Core 6.3.1: "JSON-LD production MUST include the representation-specific
    @context entry. The serialized value of @context MUST be the JSON String
    https://www.w3.org/ns/did/v1, or a JSON Array where the first item is the JSON
    String https://www.w3.org/ns/did/v1".

    Note that this property, unlike `alsoKnownAs`, may be a single string -- the spec
    says so outright, and refusing one would reject Examples 22 and 24. What may not
    happen is a layered array whose *first* item is something else: that document
    claims a different vocabulary first, and a reader that keeps the W3C terms anyway
    is reading terms into it that it did not claim.

    This is the syntactic half of 6.3.1 only. It does not expand the document, so
    terms the @context does not define are still there afterwards -- 6.3.2 asks
    conforming consumers to "drop all terms from a DID document that are not defined
    via the @context", and doing that needs a JSON-LD processor this build does not
    have. `resolve_representation()` therefore produces a JSON-LD stream only when
    6.3.1's requirement is met, and refuses that Media Type otherwise.

    That is why `application/did+ld+json` is still not a representation this
    build *returns*; it is only a representation it can now refuse to misread.
    """
    if not isinstance(document, dict):
        return "the document is a %s, not a JSON object" % (type(document).__name__,)
    if "@context" not in document:
        return ("the document carries no @context: 6.3.1 makes the entry mandatory in "
                "the JSON-LD representation")
    value = document["@context"]
    if isinstance(value, str):
        if value != DID_JSONLD_CONTEXT:
            return ("@context is %r, and 6.3.1 allows the single string %r or an array "
                    "starting with it" % (value, DID_JSONLD_CONTEXT))
        return None
    if isinstance(value, list):
        if not value:
            return "@context is an empty array: 6.3.1 requires a first item"
        if value[0] != DID_JSONLD_CONTEXT:
            return ("@context is an array whose first item is %r: 6.3.1 requires the "
                    "first item to be %r, and a layered context puts that one first"
                    % (value[0], DID_JSONLD_CONTEXT))
        return None
    return ("@context is a %s: 6.3.1 allows a JSON String or a JSON Array"
            % (type(value).__name__,))


def document_content_type_problem(content_type):
    """Return why a Content-Type is not a DID document's, or None when it is fine."""
    if content_type is None or not str(content_type).strip():
        return ("the response carries no Content-Type: a resolver that cannot tell "
                "what arrived must not treat it as a DID document")
    base = str(content_type).split(";")[0].strip().lower()
    if base in DOCUMENT_CONTENT_TYPES:
        return None
    return ("the response is %r, not a DID document media type (%s): a page, a login "
            "wall or a soft 404 arriving with 200 is not a document"
            % (base, ", ".join(DOCUMENT_CONTENT_TYPES)))


def _parse_document(body, content_type, url, size_checked=False):
    """Turn the bytes a host sent into a DID document, or refuse with a reason.

    Four checks, in this order, each with its own message: what the host *claims*
    it sent, how big it is, whether it decodes, and whether it is one JSON object.
    Keeping them separate is the point -- "not JSON" covers three different faults,
    and a caller that has to guess which one happened cannot fix any of them.
    """
    problem = document_content_type_problem(content_type)
    if problem:
        raise DIDError("document at %s: %s" % (url, problem))
    if not size_checked:
        enforce_size(None, body)
    if not isinstance(body, bytes):
        raise DIDError("document at %s: body is %r, not bytes" % (url, type(body)))
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DIDError("document at %s does not decode as UTF-8 (byte %d): %s"
                       % (url, exc.start, exc.reason)) from None
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DIDError("document at %s is not JSON (line %d column %d): %s"
                       % (url, exc.lineno, exc.colno, exc.msg)) from None
    if not isinstance(document, dict):
        raise DIDError("document at %s is a %s, and DID Core 6.1 requires all entries "
                       "of a DID document to be included in the root JSON Object"
                       % (url, type(document).__name__))
    if str(content_type).split(";")[0].strip().lower() == JSONLD_CONTENT_TYPE:
        problem = jsonld_context_problem(document)
        if problem:
            raise DIDError("document at %s is served as %s, so 6.3.1 applies: %s"
                           % (url, JSONLD_CONTENT_TYPE, problem))
    return document


def did_web_response(did, timeout=10):
    """Fetch a did:web document and report what the host actually sent.

    The bytes and the header, not a verdict: a probe has to be able to record a
    document it refused, and `_fetch_json` gives no way to say what came back.
    """
    url = did_web_url(did)
    body, content_type, status = _fetch_bytes(url, timeout)
    return {
        "url": url,
        "status": status,
        "content_type": content_type,
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "body": body,
        "context_problem": _context_problem_of_bytes(body, content_type),
    }


def _context_problem_of_bytes(body, content_type):
    """The 6.3.1 verdict on a body, only when its media type asks for it.

    A probe records bytes it may have refused, so this cannot raise: a document that
    is not JSON at all has no @context to judge, and the caller already has
    `_parse_document` for the harder verdict.
    """
    if str(content_type).split(";")[0].strip().lower() != JSONLD_CONTENT_TYPE:
        return None
    try:
        document = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return jsonld_context_problem(document)


def _wba_e1_profile(did):
    """True when a did:wba identifier uses the `e1_` path profile.

    The profile is a path segment that begins with `e1_`; the ANP text ties extra
    proof requirements to that shape and to nothing else.
    """
    _, ident = parse(did)
    return any(segment.startswith("e1_") for segment in ident.split(":")[1:])


def did_webvh_url(did_string):
    """`did:webvh:...` -> the `did.jsonl` location (implemented in did_webvh)."""
    from . import did_webvh  # local import: did_webvh imports this module
    return did_webvh.did_webvh_url(did_string)


def _fetch_text(url, timeout):
    """Fetch a `did.jsonl`, with the same host and size rules as the JSON path."""
    assert_public_host(url)
    _refuse_if_not_global(urllib.parse.urlsplit(url).hostname or "")
    request = urllib.request.Request(url, headers={
        "Accept": "text/plain, application/jsonl, application/octet-stream",
        "User-Agent": "uibc-core-did/0.1",
    })
    opener = urllib.request.build_opener(_NoDowngradeRedirect())
    with opener.open(request, timeout=timeout) as response:  # nosec B310 - https enforced above
        body = response.read(MAX_DOCUMENT_BYTES + 1)
        enforce_size(response.headers.get("Content-Length"), body)
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DIDError("the log at %s is not UTF-8 text: %s" % (url, exc)) from None


#: 3.2.1 parameters that ask for *something other than* the current document. This
#: build has no version history and no canonicalisation for a hashlink, so none of
#: them can be satisfied -- and returning the current document while the URL asks for
#: version 1 answers a different question than the one asked.
UNAVAILABLE_PARAMETERS = ("versionId", "versionTime", "hl")

#: 3.2.1: "The following table provides common DID parameters that function the same
#: way across all DID methods." No method in this build keeps versions, so the answer
#: is the same for all of them, and it is a refusal rather than a document.
_VERSION_REASONS = {
    "versionId": "3.2.1 says versionId \"Identifies a specific version of a DID "
                 "document to be resolved\"; this build keeps no version history, so "
                 "the version cannot be looked up",
    "versionTime": "3.2.1 says versionTime names \"the DID document that was valid "
                   "for a DID at a certain time\"; this build keeps no version "
                   "history, so no document can be shown to be the one valid then",
    "hl": "3.2.1 says hl is \"a resource hash of the DID document\" (HASHLINK); this "
          "build has no canonicalisation whose bytes that hash could be checked "
          "against, so it cannot honour the integrity claim",
}


#: The methods whose resolution hands back a version history this build can select
#: from. `did:webvh` is the only one: its `did.jsonl` *is* the history (see
#: `did_webvh.verify_log`). Every other method here has exactly one version, the
#: current one, which is not a history.
VERSIONED_METHODS = ("webvh", "plc")

#: The versioned methods whose history also carries a time per version. `did:webvh`
#: does: `versionTime` is a signed field of every entry. `did:plc` does not: its
#: operations carry no `createdAt` at all in the published log (see `docs/PLC.md`),
#: and the times the directory records live in audit metadata, which is not part of
#: the signed bytes -- so a time selector there would be answered from data nobody
#: signed.
VERSION_TIME_METHODS = ("webvh",)


class DIDRefused(DIDError):
    """The method refuses this identifier, for a reason it can state.

    Not `notFound` by accident and not `invalidDid` by excuse: a DID retired by a
    tombstone, or a log that does not verify, is a DID that is well formed and
    still has no document. The four resolution functions report it as `notFound`
    with the reason in the detail.
    """


class VersionNotFound(DIDError):
    """A version selector that the log does not contain."""


def select_version(history, version_id=None, version_time=None):
    """The entry a version selector picks out of a verified history, or raise.

    3.2.1 leaves the shape of `versionId` to the method ("the version ID could be
    sequential, or a UUID, or method-specific"), so the comparison is the opaque
    string the log carries -- not a number parsed out of it. `versionTime` names
    "the DID document that was valid for a DID at a certain time", which is the
    latest entry whose `versionTime` is at or before the requested instant: a
    document stays valid until the next entry replaces it.
    """
    if not history:
        raise VersionNotFound("the history is empty")
    if version_id is not None:
        for entry in history:
            if entry["versionId"] == version_id:
                return entry
        raise VersionNotFound(
            "no version has versionId %r; the log carries %d version(s): %s"
            % (version_id, len(history), ", ".join(e["versionId"] for e in history)))
    if version_time is None:
        raise VersionNotFound("no version selector was given")
    # Both sides are UTC-normalised XML datetimes of fixed width (the same rule 3.2.1
    # applies to the parameter, and the one `verify_log` enforces on every entry), so
    # the string order is the time order.
    chosen = None
    for entry in history:
        # An entry with no `versionTime` cannot be ordered in time at all. Comparing
        # it would either crash or silently treat "no time recorded" as a time.
        stamp = entry.get("versionTime")
        if stamp is None:
            continue
        if stamp <= version_time:
            chosen = entry
    if chosen is None:
        raise VersionNotFound(
            "no version was valid at or before %s; the earliest version in the log is "
            "%s (%s)" % (version_time, history[0]["versionId"], history[0]["versionTime"]))
    return chosen


def _version_selector(parts):
    """Which version this DID URL asks for, or None. Only one of the two, by design."""
    if "versionId" in parts.parameters:
        return "versionId", _pct_decode(parts.parameters["versionId"])
    if "versionTime" in parts.parameters:
        return "versionTime", parts.parameters["versionTime"]
    return None


def _selected_version(parts, timeout=10, fetcher=None, endpoint=None):
    """What a version selector picks: `(state, versionId, version_deactivated,
    did_deactivated)`.

    Two flags, not one: a *prior* version of a deactivated DID is still resolvable and
    the specification only requires the flag in the metadata, while the deactivated
    version itself may not have its document returned at all."""
    method, _ident = parse(parts.did)
    result = _resolve_document(parts.did, timeout=timeout, fetcher=fetcher,
                               endpoint=endpoint, with_result=True)
    history = result.get("history") if isinstance(result, dict) else None
    if not history:
        raise VersionNotFound(
            "the %s method hands back no version history: 3.2.1 leaves versions to "
            "the method, and this build can only select one where the method keeps "
            "them" % (method,))
    selector = _version_selector(parts)
    version_id, version_time = (None, None)
    if selector[0] == "versionId":
        version_id = selector[1]
    else:
        version_time = selector[1]
    entry = select_version(history, version_id=version_id, version_time=version_time)
    state = entry.get("state")
    if state is None and method == "plc":
        # `did:plc` hands back the CIDs and renders the document for the version that
        # was asked for: rendering every prefix up front would verify each signature
        # once per version it precedes, and only one version is ever wanted.
        from . import did_plc  # local import: it imports this module lazily too
        rendered = did_plc.document_for_version(
            parts.did, result["operations"], entry["versionId"],
            published_cids=result.get("published_cids"),
            # the log was already verified for this request: handing the verdict over
            # keeps a version selection at one verification of the log, not two
            verdict=result.get("verdict"))
        state = rendered["document"]
    if state is None:
        raise VersionNotFound(
            "the %s method named version %s but handed back no state for it"
            % (method, entry["versionId"]))
    return (state, entry["versionId"], bool(entry.get("deactivated")),
            bool(result.get("deactivated")))


def unavailable_parameter_problem(parts, versioned=False, method=None):
    """Why this DID URL asks for something this build cannot produce, or None.

    "Adding a DID parameter to a DID URL means that the parameter becomes part of
    the identifier for a resource" (3.2.1). So a request carrying one of these is a
    request for a *different* resource, and answering with the current document
    would be answering a question nobody asked. `service` and `relativeRef` are not
    here: they are honoured, in `dereference`.
    """
    asked = [name for name in UNAVAILABLE_PARAMETERS if name in parts.parameters]
    if not asked:
        return None
    if versioned and asked == ["versionId"]:
        # A method that does keep versions can answer this one. `hl` still cannot be
        # checked, and two selectors at once still have no rule to combine them.
        return None
    if versioned and asked == ["versionTime"]:
        if method in VERSION_TIME_METHODS:
            return None
        return ("the %s method's log records no time in its signed bytes: the times the "
                "directory keeps are audit metadata beside the operation, so 3.2.1's "
                "'the DID document that was valid at a certain time' cannot be answered "
                "from what a stranger can check" % (method,))
    if len(asked) > 1:
        # Two selectors that the spec does not order: 3.2.1 gives no rule for
        # "versionId 1 at versionTime T", so picking one would be this build's
        # invention rather than the spec's answer.
        return ("the DID URL carries %s together: 3.2.1 gives no rule for combining "
                "version selectors, and this build will not invent one"
                % " and ".join(asked))
    return _VERSION_REASONS[asked[0]]


def resolve(did, timeout=10, fetcher=None, endpoint=None, with_result=False):
    """Resolve a DID (or a DID URL with a fragment) to a document.

    A fragment does not change which document is fetched -- it names a key inside it.
    So the document is fetched and checked as usual, and the fragment is only
    *validated*: it must name a verification method the document actually declares.
    Silently ignoring it would let a caller believe it had pinned `#key-2` while
    reading `#key-1`.
    """
    try:
        parts = did_url(did)
    except DIDError:
        parts = None
    if parts is not None:
        method, _ident = parse(parts.did)
        versioned = method in VERSIONED_METHODS and _version_selector(parts) is not None
        problem = unavailable_parameter_problem(parts, versioned, method)
        if problem:
            raise DIDError("%s: %s" % (did, problem))
        if versioned:
            # A version this build can select wins over "the current one": the
            # parameter is part of the identifier, so the current document is not
            # what was asked for.
            state, version_id, version_deactivated, _did_deactivated = _selected_version(
                parts, timeout=timeout, fetcher=fetcher, endpoint=endpoint)
            if version_deactivated:
                # did:webvh: "a resolver MUST NOT return the DIDDoc" for a deactivated
                # DID. `resolve` hands back a document or nothing, so this is a raise;
                # `resolve_with_metadata` carries the flag in document metadata.
                raise DIDError(
                    "version %s is deactivated: a resolver MUST NOT return the DIDDoc "
                    "of a deactivated DID" % (version_id,))
            if parts.fragment is not None:
                wanted = parts.did + "#" + parts.fragment
                if wanted not in verification_method_ids(state):
                    raise DIDError(
                        "version %s does not declare %r (it declares: %s)"
                        % (version_id, wanted,
                           ", ".join(verification_method_ids(state)) or "none"))
            return state
    base, fragment = split_did_url(did)
    # A caller that wants a document still has to be told "deactivated", and only the
    # method's result carries that: so the versioned methods are always asked for their
    # result here, and the document is unwrapped below when that is what was wanted.
    base_method, _ident = parse(base)
    document = _resolve_document(base, timeout=timeout, fetcher=fetcher,
                                endpoint=endpoint,
                                with_result=with_result or base_method in VERSIONED_METHODS)
    if isinstance(document, dict) and "document" in document:
        # `with_result=True` asked for the method's evidence, not for a document, so a
        # deactivated DID still hands its verification result back. Only a caller that
        # asked for a document is refused one.
        if document.get("deactivated") and not with_result:
            raise DIDError("%s is deactivated: a resolver MUST NOT return its DIDDoc"
                           % (base,))
        if not with_result:
            document = document["document"]
    if fragment is not None:
        inner = document["document"] if with_result else document
        wanted = base + "#" + fragment
        if wanted not in verification_method_ids(inner):
            raise DIDError("the DID URL names %r, which the document does not declare "
                           "(it declares: %s)"
                           % (wanted, ", ".join(verification_method_ids(inner)) or "none"))
    return document


#: The three common error values DID Core 7.1.2 defines for resolution metadata.
DID_RESOLUTION_ERRORS = ("invalidDid", "notFound", "representationNotSupported")

#: The representations this build can hand back as a data model. JSON-LD is not
#: one of them: nothing here processes a @context, so claiming
#: `application/did+ld+json` would promise expansion this build cannot perform.
RESOLVE_REPRESENTATIONS = ("application/did+json",)


#: The DID document metadata properties 7.1.3 defines and this build can judge. Two
#: kinds of rule: the timestamps (`created`, `updated`, `nextUpdate`) share one format,
#: and `deactivated` is a boolean that may not travel as the string "true".
JUDGED_DOCUMENT_METADATA = ("created", "updated", "deactivated", "nextUpdate",
                            "versionId", "nextVersionId", "equivalentId", "canonicalId")

#: 7.1.3 uses one sentence for three of them: "a string formatted as an XML Datetime
#: normalized to UTC 00:00:00 and without sub-second decimal precision".
_TIMESTAMP_METADATA = ("created", "updated", "nextUpdate")


def _metadata_timestamp_problem(value, name):
    """Why this metadata timestamp breaks 7.1.3's one format, or None.

    The same shape as the `versionTime` DID URL parameter, deliberately: one rule in
    the spec, one check in this build, so the two cannot drift apart.
    """
    if not isinstance(value, str):
        return "%s is a %s, and 7.1.3 requires a UTC XML datetime string" % (
            name, type(value).__name__)
    try:
        _check_xsd_datetime_utc(value, name, what="metadata property")
    except DIDError as exc:
        return str(exc)
    return None


def _metadata_ascii_problem(value, name):
    """Why this metadata value is not the ASCII string 7.1.3 asks for, or None."""
    if not isinstance(value, str):
        return "%s is a %s, and 7.1.3 requires an ASCII string" % (
            name, type(value).__name__)
    if not value.isascii():
        return "%s carries a non-ASCII character (%r): 7.1.3 asks for an ASCII string" % (
            name, value)
    if not value:
        return "%s is empty, and an empty version identifier says nothing" % (name,)
    return None


def _same_method(did, other, property_name):
    """7.1.3: both properties must be produced by, and a form of, the same method."""
    if other == did:
        return None
    method, other_method = parse(did)[0], parse(other)[0]
    if method != other_method:
        return ("%s names %r, produced by did:%s, and 7.1.3 requires a form of the "
                "same DID method as the id %r (did:%s): cross-method equivalence is "
                "what alsoKnownAs is for, and it is a weaker claim (9.14)"
                % (property_name, other, other_method, did, method))
    return None


def equivalent_ids(document_metadata, did):
    """The DID method's alternative forms of this DID, checked against 7.1.3.

    "If present, the value MUST be a set where each item is a string that conforms
    to the rules in Section 3.1 DID Syntax" -- a set, so not a single string, which
    is the shape most resolvers emit.

    "Each equivalentId DID value MUST be produced by, and a form of, the same DID
    method as the id property value." That is the sharp one: it is the difference
    between this and `alsoKnownAs` (9.14: "a much stronger form of equivalence
    because the equivalence MUST be guaranteed by the governing DID method"), and a
    `did:plc` value offered as an alternative form of a `did:web` is not a weaker
    claim about the same subject -- it is a claim the property cannot make.
    """
    if not isinstance(document_metadata, dict):
        raise DIDError("DID document metadata must be a map")
    if "equivalentId" not in document_metadata:
        return ()
    claimed = document_metadata["equivalentId"]
    if isinstance(claimed, str):
        raise DIDError("equivalentId is %r: 7.1.3 requires a set, and a single string "
                       "is what canonicalId is for" % (claimed,))
    if not isinstance(claimed, list):
        raise DIDError("equivalentId is a %s, and 7.1.3 requires a set"
                       % (type(claimed).__name__,))
    ids = []
    for item in claimed:
        if not isinstance(item, str):
            raise DIDError("an equivalentId entry is %r, not a string"
                           % (type(item).__name__,))
        parse(item)
        problem = _same_method(did, item, "equivalentId")
        if problem:
            raise DIDError(problem)
        if item in ids:
            raise DIDError("equivalentId names %r twice: a set does not carry the same "
                           "item twice" % (item,))
        ids.append(item)
    return tuple(ids)


def canonical_id(document_metadata, did):
    """The method's canonical form of this DID, or None, checked against 7.1.3."""
    if not isinstance(document_metadata, dict):
        raise DIDError("DID document metadata must be a map")
    if "canonicalId" not in document_metadata:
        return None
    claimed = document_metadata["canonicalId"]
    if isinstance(claimed, list):
        raise DIDError("canonicalId is a set: 7.1.3 says it is associated with a "
                       "single value rather than a set, which is equivalentId's job")
    if not isinstance(claimed, str):
        raise DIDError("canonicalId is a %s, and 7.1.3 requires a string"
                       % (type(claimed).__name__,))
    parse(claimed)
    problem = _same_method(did, claimed, "canonicalId")
    if problem:
        raise DIDError(problem)
    return claimed


def document_metadata_problem(document_metadata, did):
    """Why this DID document metadata cannot be read as 7.1.3 metadata, or None.

    Only the two keys this build can judge are judged; an absent key is not a fault,
    because both properties are MAY. Unknown keys are not a fault either -- the
    registry is open, and refusing a method's own extension would refuse documents
    the spec allows.
    """
    if not isinstance(document_metadata, dict):
        return "DID document metadata is a %s, and 7.3 requires a map" % (
            type(document_metadata).__name__,)
    for name in _TIMESTAMP_METADATA:
        if name in document_metadata:
            problem = _metadata_timestamp_problem(document_metadata[name], name)
            if problem:
                return problem
    if "deactivated" in document_metadata:
        claimed = document_metadata["deactivated"]
        # 7.1.3 says the boolean true/false outright; "true" the string is not it.
        if not isinstance(claimed, bool):
            return ("deactivated is a %s (%r): 7.1.3 requires the boolean true or "
                    "false, and no other type reads as it"
                    % (type(claimed).__name__, claimed))
    for name in ("versionId", "nextVersionId"):
        if name in document_metadata:
            problem = _metadata_ascii_problem(document_metadata[name], name)
            if problem:
                return problem
    try:
        equivalent_ids(document_metadata, did)
        canonical_id(document_metadata, did)
    except DIDError as exc:
        return str(exc)
    return None


class DIDResolutionResult:
    """The triple DID Core 7.1 makes a resolution return: document and two metadata.

    `did_resolution_metadata` carries `error` when there is an error -- "This
    property is REQUIRED when there is an error in the resolution process", "The
    value of this property MUST be a single keyword ASCII string". It carries no
    `contentType`: that property "MUST NOT be present if the resolve function was
    called", and this is the resolve function (a data model), not
    resolveRepresentation (a byte stream).
    """

    __slots__ = ("did", "did_document", "did_resolution_metadata",
                 "did_document_metadata")

    def __init__(self, did, did_document=None, error=None, detail=None,
                 did_document_metadata=None):
        self.did = did
        self.did_document = did_document
        metadata = {}
        if error is not None:
            metadata["error"] = error
            if detail:
                # Not a DID Core property: the explanation this build needs to make
                # a refusal actionable, kept under a name the spec does not define
                # so no consumer mistakes it for a registered value.
                metadata["uibcDetail"] = detail
        self.did_resolution_metadata = metadata
        if did_document_metadata:
            # A method can hand its own metadata in; this build still refuses the two
            # keys it can judge when they are wrong, rather than passing them on.
            problem = document_metadata_problem(did_document_metadata, did)
            if problem:
                raise DIDError("%s: %s" % (did, problem))
        self.did_document_metadata = dict(did_document_metadata or {})

    @property
    def ok(self):
        return self.did_document is not None and "error" not in self.did_resolution_metadata

    @property
    def error(self):
        return self.did_resolution_metadata.get("error")

    def as_dict(self):
        """The 7.1 triple, with `didDocument` omitted when resolution failed."""
        out = {"didResolutionMetadata": dict(self.did_resolution_metadata),
               "didDocumentMetadata": dict(self.did_document_metadata)}
        if self.did_document is not None:
            out["didDocument"] = self.did_document
        return out

    def __repr__(self):
        return "DIDResolutionResult(did=%r, ok=%r, error=%r)" % (
            self.did, self.ok, self.error)


#: 7.1: "The resolve function returns the DID document in its abstract form (a map). The
#: resolveRepresentation function returns a byte stream ... in the corresponding
#: representation." 6.3 names two media types for a DID document, and 6.3.1 requires the
#: JSON-LD one to carry `@context`, which is why the second is conditional below.
REPRESENTATION_MEDIA_TYPES = ("application/did+json", "application/did+ld+json")
JSONLD_MEDIA_TYPE = "application/did+ld+json"


def _representation_media_type(accept):
    """The media type a caller asked for, normalised, or a typed refusal."""
    if accept is None:
        return "application/did+json"
    if not isinstance(accept, str) or not accept.strip():
        raise DIDError("accept must be a Media Type string, got %r" % (accept,))
    base = accept.split(";")[0].strip().lower()
    if base not in REPRESENTATION_MEDIA_TYPES:
        raise _RepresentationNotSupported(accept, base, supported=REPRESENTATION_MEDIA_TYPES)
    return base


class DIDRepresentationResult:
    """7.1's resolveRepresentation triple: metadata, a byte stream, document metadata.

    `didResolutionMetadata` "MUST contain a contentType property containing the Media
    Type of the representation found in the didDocumentStream" whenever
    resolveRepresentation was called -- so it is set here even when the stream came back
    empty, and it is not set on a refusal, where there is no stream to describe and
    claiming a Media Type would describe bytes that do not exist.
    """

    __slots__ = ("did", "did_document_stream", "did_document_metadata",
                 "did_resolution_metadata", "content_type")

    def __init__(self, did, stream=None, content_type=None, error=None, detail=None,
                 did_document_metadata=None):
        self.did = did
        self.did_document_stream = stream
        self.content_type = content_type
        metadata = {}
        if content_type:
            metadata["contentType"] = content_type
        if error is not None:
            metadata["error"] = error
            if detail:
                metadata["uibcDetail"] = detail
        self.did_resolution_metadata = metadata
        if did_document_metadata:
            problem = document_metadata_problem(did_document_metadata, did)
            if problem:
                raise DIDError("%s: %s" % (did, problem))
        self.did_document_metadata = dict(did_document_metadata or {})

    @property
    def ok(self):
        return (self.did_document_stream is not None
                and "error" not in self.did_resolution_metadata)

    @property
    def error(self):
        return self.did_resolution_metadata.get("error")

    def as_dict(self):
        out = {"didResolutionMetadata": dict(self.did_resolution_metadata),
               "didDocumentMetadata": dict(self.did_document_metadata)}
        if self.did_document_stream is not None:
            out["didDocumentStream"] = self.did_document_stream
        return out

    def __repr__(self):
        return "DIDRepresentationResult(did=%r, ok=%r, error=%r)" % (
            self.did, self.ok, self.error)


def _serialise_document(document):
    """The document as bytes: same map, no whitespace, in the order it was built."""
    import json

    return json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def resolve_representation(did, timeout=10, fetcher=None, endpoint=None,
                           accept="application/did+json", did_document_metadata=None):
    """Return the DID document as a byte stream, the way 7.1's second function does.

    The JSON-LD stream is only produced when the document can actually be one: 6.3.1
    says "JSON-LD production MUST include the representation-specific @context
    property", and a document without it would be handed to a consumer as JSON-LD that
    is not JSON-LD. A caller asking for it on such a document gets
    `representationNotSupported` naming the reason, not bytes that quietly claim
    otherwise.
    """
    try:
        parts = did_url(did)
    except DIDError as exc:
        return DIDRepresentationResult(did, error="invalidDid", detail=str(exc),
                                       did_document_metadata=did_document_metadata)
    if parts.path:
        raise DIDError("the DID URL %r carries a path: a path names a resource under "
                       "a service, and resolving does not dereference one" % (did,))
    method, _ident = parse(parts.did)
    versioned = method in VERSIONED_METHODS and _version_selector(parts) is not None
    problem = unavailable_parameter_problem(parts, versioned, method)
    if problem:
        return DIDRepresentationResult(did, error="notFound", detail=problem,
                                       did_document_metadata=did_document_metadata)
    selected = None
    if versioned:
        try:
            selected, _version_id, version_deactivated, _did_deactivated = \
                _selected_version(parts, timeout=timeout, fetcher=fetcher,
                                  endpoint=endpoint)
            if version_deactivated:
                return DIDRepresentationResult(
                    did, error="notFound",
                    detail="the selected version is deactivated, so no DIDDoc may be "
                           "returned and there is no document to represent",
                    did_document_metadata=did_document_metadata)
        except DIDError as exc:
            return DIDRepresentationResult(did, error="notFound", detail=str(exc),
                                           did_document_metadata=did_document_metadata)
    try:
        media_type = _representation_media_type(accept)
    except _RepresentationNotSupported as exc:
        return DIDRepresentationResult(did, error="representationNotSupported",
                                       detail=str(exc),
                                       did_document_metadata=did_document_metadata)
    if selected is not None:
        document = selected
    else:
        try:
            document = _resolve_document(parts.did, timeout=timeout, fetcher=fetcher,
                                        endpoint=endpoint,
                                        with_result=method in VERSIONED_METHODS)
        except UnsupportedMethod as exc:
            return DIDRepresentationResult(did, error="notFound", detail=str(exc),
                                           did_document_metadata=did_document_metadata)
        except (urllib.error.URLError, OSError) as exc:
            return DIDRepresentationResult(
                did, error="notFound",
                detail="the document could not be obtained: %s" % exc,
                did_document_metadata=did_document_metadata)
        if isinstance(document, dict) and "document" in document:
            if document.get("deactivated"):
                return DIDRepresentationResult(
                    did, error="notFound",
                    detail="the DID is deactivated, so no DIDDoc may be returned and "
                           "there is no document to represent",
                    did_document_metadata=did_document_metadata)
            document = document["document"]
    if parts.fragment is not None:
        wanted = parts.did + "#" + parts.fragment
        if wanted not in verification_method_ids(document):
            return DIDRepresentationResult(
                did, error="notFound",
                detail="the DID URL names %r, which the document does not declare "
                        "(it declares: %s)"
                        % (wanted, ", ".join(verification_method_ids(document)) or "none"),
                did_document_metadata=did_document_metadata)
    if media_type == JSONLD_MEDIA_TYPE:
        problem = jsonld_context_problem(document)
        if problem:
            return DIDRepresentationResult(
                did, error="representationNotSupported",
                detail="the document cannot be a JSON-LD stream: %s" % problem,
                did_document_metadata=did_document_metadata)
        if "@context" not in document:
            return DIDRepresentationResult(
                did, error="representationNotSupported",
                detail="the document carries no @context, and 6.3.1 requires one in "
                       "JSON-LD production",
                did_document_metadata=did_document_metadata)
    return DIDRepresentationResult(did, stream=_serialise_document(document),
                                   content_type=media_type,
                                   did_document_metadata=did_document_metadata)


#: 7.2.2 defines exactly two common error values for dereferencing. `invalidDid` and
#: `representationNotSupported` belong to 7.1.2 and are not borrowed here: a DID URL
#: that does not parse is `invalidDidUrl`, and anything that cannot be dereferenced is
#: `notFound`. A caller asking for a Media Type this build cannot produce raises,
#: because no code in 7.2.2 says "the Media Type you asked for is not available".
DEREFERENCING_ERRORS = ("invalidDidUrl", "notFound")


class DIDDereferenceResult:
    """7.2's triple: dereferencingMetadata, contentStream, contentMetadata.

    "If the dereferencing is unsuccessful, this value MUST be empty" (contentStream)
    and "this output MUST be an empty metadata structure" (contentMetadata), so a
    failure carries no stream and empty content metadata rather than a half-filled
    answer. `contentType` is set only where a Media Type actually describes the
    stream: DID Core 6.3 names types for *DID documents*, and none for a bare
    verification method or service entry, so those come back without one instead of
    with a type this build invented.
    """

    __slots__ = ("did_url", "content_stream", "content_metadata",
                 "dereferencing_metadata", "content_type")

    def __init__(self, did_url, content_stream=None, content_type=None, error=None,
                 detail=None, content_metadata=None):
        self.did_url = did_url
        self.content_stream = content_stream
        self.content_type = content_type
        metadata = {}
        if content_type:
            metadata["contentType"] = content_type
        if error is not None:
            metadata["error"] = error
            if detail:
                metadata["uibcDetail"] = detail
        self.dereferencing_metadata = metadata
        self.content_metadata = dict(content_metadata or {}) if content_stream is not None else {}

    @property
    def ok(self):
        return (self.content_stream is not None
                and "error" not in self.dereferencing_metadata)

    @property
    def error(self):
        return self.dereferencing_metadata.get("error")

    def as_dict(self):
        out = {"dereferencingMetadata": dict(self.dereferencing_metadata),
               "contentMetadata": dict(self.content_metadata)}
        if self.content_stream is not None:
            out["contentStream"] = self.content_stream
        return out

    def __repr__(self):
        return "DIDDereferenceResult(did_url=%r, ok=%r, error=%r)" % (
            self.did_url, self.ok, self.error)


def _entry_map(document, wanted, property_name):
    """The raw entry of `property_name` whose absolute id is `wanted`, id made absolute.

    The entry comes back as authored except for its `id`: a `#key-1` handed to a
    caller that never saw this document names nothing on its own, and DID Core
    resolves relative ids against the document id anyway, so the absolute form is
    the same entry read correctly rather than a different one.
    """
    subject = document.get("id")
    if not isinstance(subject, str):
        return None
    entries = document.get(property_name)
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        return None
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            continue
        if resolve_method_id(subject, entry["id"]) == wanted:
            out = dict(entry)
            out["id"] = wanted
            return out
    return None


def _method_map(document, wanted):
    """The raw verification method map whose id resolves to `wanted`, or None."""
    subject = document.get("id")
    methods = document.get("verificationMethod")
    if isinstance(methods, dict):
        methods = [methods]
    if not isinstance(methods, list) or not isinstance(subject, str):
        return None
    for method in methods:
        if not isinstance(method, dict) or not isinstance(method.get("id"), str):
            continue
        if resolve_method_id(subject, method["id"]) == wanted:
            return method
    return None


def dereference(url, accept="application/did+json", timeout=10, fetcher=None,
                endpoint=None, resource_fetcher=None):
    """Dereference a DID URL into a resource, the way 7.2 defines the third function.

    Three outcomes, and the spec's own words for each:

    - no path and no service parameter: the resource is the DID document itself, so
      the stream is the document in the representation `accept` names (the same
      conditional JSON-LD rule as `resolve_representation`);
    - a fragment naming a verification method or a service: the stream is that
      entry, taken from the document that was just resolved;
    - a `?service=` parameter: 3.2.1 says the `service` parameter "Identifies a
      service from the DID document by service ID", and `relativeRef` names a
      resource "at a service endpoint". That resource is outside the document, so it
      comes from `resource_fetcher(target_url, timeout)` and returns
      `(body, content_type)`; with no such fetcher wired the answer is `notFound`
      with the reason, not a silent success.

    A path alone stays `notFound`. 3.2 Path: "path semantics can be specified by
    DID Methods" -- there is no method-independent rule to apply, and inventing one
    (say, "take the first service") would answer a question the spec leaves to the
    method.
    """
    try:
        parts = did_url(url)
    except DIDError as exc:
        return DIDDereferenceResult(url, error="invalidDidUrl", detail=str(exc))
    media_type = accept
    method, _ident = parse(parts.did)
    versioned = method in VERSIONED_METHODS and _version_selector(parts) is not None
    problem = unavailable_parameter_problem(parts, versioned, method)
    if problem:
        return DIDDereferenceResult(url, error="notFound", detail=problem)
    try:
        if versioned:
            document, version_id, version_deactivated, _did_deactivated = \
                _selected_version(parts, timeout=timeout, fetcher=fetcher,
                                  endpoint=endpoint)
            if version_deactivated:
                return DIDDereferenceResult(
                    url, error="notFound",
                    detail="version %s is deactivated: no DIDDoc may be returned, so "
                           "there is nothing to dereference into" % (version_id,))
        else:
            document = _resolve_document(parts.did, timeout=timeout, fetcher=fetcher,
                                        endpoint=endpoint,
                                        with_result=method in VERSIONED_METHODS)
            if isinstance(document, dict) and "document" in document:
                if document.get("deactivated"):
                    return DIDDereferenceResult(
                        url, error="notFound",
                        detail="the DID is deactivated: no DIDDoc may be returned, so "
                               "there is nothing to dereference into")
                document = document["document"]
    except (UnsupportedMethod, DIDRefused) as exc:
        return DIDDereferenceResult(url, error="notFound", detail=str(exc))
    except VersionNotFound as exc:
        return DIDDereferenceResult(url, error="notFound", detail=str(exc))
    except (urllib.error.URLError, OSError) as exc:
        return DIDDereferenceResult(
            url, error="notFound",
            detail="the DID document could not be obtained: %s" % exc)
    if "service" in parts.parameters:
        try:
            service = service_for_url(document, url)
        except DIDError as exc:
            return DIDDereferenceResult(url, error="notFound", detail=str(exc))
        endpoints = service["serviceEndpoint"]
        if len(endpoints) != 1:
            return DIDDereferenceResult(
                url, error="notFound",
                detail="service %r offers %d endpoints; without a selected endpoint "
                       "there is no address to dereference the reference against"
                       % (service["id"], len(endpoints)))
        target = str(endpoints[0])
        if "relativeRef" in parts.parameters:
            target = urllib.parse.urljoin(
                target, _pct_decode(parts.parameters["relativeRef"]))
        if parts.fragment:
            target = target + "#" + parts.fragment
        if resource_fetcher is None:
            return DIDDereferenceResult(
                url, error="notFound",
                detail="%s names a resource outside the DID document, and no "
                       "resource fetcher is wired" % (target,))
        try:
            fetched = resource_fetcher(target, timeout)
        except (urllib.error.URLError, OSError) as exc:
            return DIDDereferenceResult(
                url, error="notFound",
                detail="the resource at %s could not be obtained: %s" % (target, exc))
        body, content_type = fetched[0], fetched[1]
        if isinstance(body, str):
            body = body.encode("utf-8")
        return DIDDereferenceResult(url, content_stream=body,
                                   content_type=content_type)
    if "relativeRef" in parts.parameters:
        # 3.2.1: relativeRef names a resource "at a service endpoint, which is
        # selected ... by using the service parameter". No service, no endpoint.
        return DIDDereferenceResult(
            url, error="notFound",
            detail="%r carries relativeRef but no service parameter: the reference has "
                   "to be resolved against a service endpoint, and none is named"
                   % (url,))
    if parts.path:
        return DIDDereferenceResult(
            url, error="notFound",
            detail="%r carries a path, and 3.2 Path leaves path semantics to the DID "
                   "method: this build has no method-independent rule to apply"
                   % (parts.path,))
    if parts.fragment:
        wanted = parts.did + "#" + parts.fragment
        entry = _entry_map(document, wanted, "verificationMethod")
        if entry is None:
            entry = _entry_map(document, wanted, "service")
        if entry is not None:
            return DIDDereferenceResult(
                url, content_stream=_serialise_document(entry))
        return DIDDereferenceResult(
            url, error="notFound",
            detail="the fragment names %r, which is neither a verification method nor "
                   "a service of the document" % (wanted,))
    try:
        base = _representation_media_type(media_type)
    except _RepresentationNotSupported as exc:
        raise DIDError("dereference: %s" % exc)
    if base == JSONLD_MEDIA_TYPE:
        problem = jsonld_context_problem(document)
        if problem:
            raise DIDError("dereference: the document cannot be a JSON-LD stream: %s"
                           % problem)
        if "@context" not in document:
            raise DIDError("dereference: the document carries no @context, and 6.3.1 "
                           "requires one in JSON-LD production")
    return DIDDereferenceResult(url, content_stream=_serialise_document(document),
                               content_type=base)


def _representation(accept):
    """Normalise `accept` and refuse a representation this build cannot produce."""
    if accept is None:
        return None
    if not isinstance(accept, str) or not accept.strip():
        raise DIDError("accept must be a Media Type string, got %r" % (accept,))
    base = accept.split(";")[0].strip().lower()
    if base not in RESOLVE_REPRESENTATIONS:
        raise _RepresentationNotSupported(accept, base)
    return base


class _RepresentationNotSupported(DIDError):
    """Raised where a refusal has to become the `representationNotSupported` code."""

    def __init__(self, asked, base, supported=None, why=None):
        supported = RESOLVE_REPRESENTATIONS if supported is None else supported
        msg = why or ("this build resolves to a data model; it cannot return %r "
                      "(supported: %s)" % (asked, ", ".join(supported)))
        super().__init__(msg)
        self.asked = asked
        self.base = base


def resolve_with_metadata(did, timeout=10, fetcher=None, endpoint=None, accept=None):
    """Resolve a DID and report the outcome the way 7.1 says to report it.

    `resolve()` raises; that is fine for a caller that only wants a document and
    cannot use a partial answer, but it is not what 7.1 describes. This returns the
    triple, with `error` set to one of the three common values, and raises only for
    the case the three common values do not cover: a document that *was* obtained
    and then failed the shape checks. Borrowing `invalidDid` for that would blame
    the DID string, which is not what went wrong, and `notFound` would deny that
    anything was found.
    """
    try:
        parts = did_url(did)
    except DIDError as exc:
        return DIDResolutionResult(did, error="invalidDid", detail=str(exc))
    base, fragment = parts.did, parts.fragment
    if parts.path:
        # Valid syntax, wrong function: 7.2 dereferences a path, 7.1 resolves a DID.
        # None of the three common error values says "you called the wrong function",
        # so this is raised rather than coded. Calling it invalidDid would blame the
        # identifier, which is perfectly well formed.
        raise DIDError("the DID URL %r carries a path: a path names a resource under "
                       "a service, and resolving does not dereference one" % (did,))
    parts = did_url(did)
    method, _ident = parse(parts.did)
    versioned = method in VERSIONED_METHODS and _version_selector(parts) is not None
    problem = unavailable_parameter_problem(parts, versioned, method)
    if problem:
        return DIDResolutionResult(did, error="notFound", detail=problem)
    if versioned:
        try:
            state, version_id, version_deactivated, did_deactivated = _selected_version(
                parts, timeout=timeout, fetcher=fetcher, endpoint=endpoint)
        except DIDError as exc:
            return DIDResolutionResult(did, error="notFound", detail=str(exc))
        if fragment is not None and (base + "#" + fragment) not in verification_method_ids(state):
            return DIDResolutionResult(
                did, error="notFound",
                detail="version %s does not declare %r"
                       % (version_id, base + "#" + fragment))
        if did_deactivated:
            # "When such a DID is resolved in this way, the DID Resolution Metadata MUST
            # include the property name and value `deactivated: true`" -- for any version
            # of a deactivated DID. Whether a *document* comes back is a separate
            # question: a prior version's document is still the answer to "what did
            # version 1 say", and the deactivated one's is not.
            return DIDResolutionResult(
                did, did_document=None if version_deactivated else state,
                did_document_metadata={"versionId": version_id, "deactivated": True})
        return DIDResolutionResult(did, did_document=state,
                                   did_document_metadata={"versionId": version_id})
    try:
        _representation(accept)
    except _RepresentationNotSupported as exc:
        return DIDResolutionResult(did, error="representationNotSupported",
                                   detail=str(exc))
    try:
        # `with_result` is asked for where a method can say more than "here is a
        # document" -- did:webvh says whether the DID is deactivated, and that flag
        # decides whether a document may be returned at all.
        method_of_base, _ident = parse(base)
        document = _resolve_document(base, timeout=timeout, fetcher=fetcher,
                                     endpoint=endpoint,
                                     with_result=method_of_base in VERSIONED_METHODS)
    except (UnsupportedMethod, DIDRefused) as exc:
        return DIDResolutionResult(did, error="notFound", detail=str(exc))
    except (urllib.error.URLError, OSError) as exc:
        return DIDResolutionResult(did, error="notFound",
                                   detail="the document could not be obtained: %s" % exc)
    if isinstance(document, dict) and "document" in document:
        if document.get("deactivated"):
            # did:webvh: a resolver MUST NOT return the DIDDoc of a deactivated DID and
            # MUST include `deactivated: true` in the resolution metadata. No error is
            # claimed: the DID was found, and found to be retired.
            return DIDResolutionResult(did, did_document_metadata={"deactivated": True})
        document = document["document"]
    if fragment is not None:
        wanted = base + "#" + fragment
        if wanted not in verification_method_ids(document):
            return DIDResolutionResult(
                did, error="notFound",
                detail="the DID URL names %r, which the document does not declare "
                        "(it declares: %s)"
                        % (wanted, ", ".join(verification_method_ids(document)) or "none"))
    return DIDResolutionResult(did, did_document=document, did_document_metadata={})
    # `did_document_metadata` is empty on purpose: 7.1.3 says `created` and
    # `updated` SHOULD be present, and no resolution rule in this build knows a
    # creation time. An empty object says "nothing recorded"; a made-up timestamp
    # would say something false.


def _resolve_document(did, timeout=10, fetcher=None, endpoint=None, with_result=False):
    """Resolve a bare DID to a document.

    `fetcher(url, timeout)` is injectable for tests. `endpoint` is used only by
    the registry-resolved China methods, and is never defaulted.

    `with_result=True` returns the method's full verification result instead of
    the bare document, for callers that must report *what was verified*
    (`did:webvh` returns the signature/witness evidence it actually checked).
    """
    method, ident = parse(did)
    if method == "key":
        prefix, raw = _multibase_decode(ident)
        if prefix not in KEY_TYPES:
            raise DIDError("did:key multicodec prefix %s is not one of %s"
                           % (prefix.hex(), ", ".join(sorted(v[0] for v in KEY_TYPES.values()))))
        expected = KEY_TYPES[prefix][1]
        if len(raw) != expected:
            raise DIDError("did:key type %s carries %d bytes, got %d"
                           % (KEY_TYPES[prefix][0], expected, len(raw)))
        return did_key_document_for(prefix, raw, did)
    if method == "jwk":
        return did_jwk_document(did)
    if method == "peer":
        from . import did_peer  # local import: did_peer imports this module's helpers
        return did_peer.resolve(did)
    if method == "pkh":
        from . import did_pkh  # local import: did_pkh imports this module's helpers
        return did_pkh.resolve(did)
    if method in ("web", "wba"):
        url = _https_did_url(did, method)
        if not url.startswith("https://"):
            raise DIDError("did:%s must resolve over https" % method)
        # The host policy belongs to the resolution contract, not to the transport.
        # It used to live only inside _fetch_json, so any caller that injected its
        # own fetcher (tests, the bench's local-server cases, adapters) resolved
        # did:web:127.0.0.1 happily -- the check applied or not depending on which
        # code path carried the bytes. Same argument for the size cap below.
        assert_public_host(url)
        document = (fetcher or _fetch_json)(url, timeout)
        if not isinstance(document, dict):
            raise DIDError("did:%s document must be a JSON object" % method)
        if len(json.dumps(document).encode("utf-8")) > MAX_DOCUMENT_BYTES:
            raise DIDError("did:%s document exceeds the %d-byte cap (measured after transport)"
                           % (method, MAX_DOCUMENT_BYTES))
        if document.get("id") != did:
            raise DIDError("document id %r does not match %r"
                           % (document.get("id"), did))
        if method == "wba" and _wba_e1_profile(did):
            # ANP 2.5.2 requires a DataIntegrityProof/eddsa-jcs-2022 over the
            # e1_ path profile. Absence is a defect; presence is not evidence
            # here, because this build cannot canonicalise JCS. The adapter
            # therefore stops at INCONCLUSIVE for this shape.
            if not document.get("proof"):
                raise DIDError("did:wba e1_ document carries no proof; the "
                               "specification requires DataIntegrityProof/"
                               "eddsa-jcs-2022")
        return document
    if method == "plc":
        from . import did_plc  # local import: it imports this module's helpers
        try:
            result = did_plc.resolve(did, timeout=timeout, fetcher=fetcher,
                                     endpoint=endpoint)
        except did_plc.PlcError as exc:
            # A retired DID, a log that does not verify, an unreadable payload: each
            # is a stated refusal, and each surfaces as `notFound` with that reason.
            raise DIDRefused(str(exc))
        return result if with_result else result["document"]
    if method == "webvh":
        from . import did_webvh  # local import: it imports this module's helpers
        url = did_webvh.did_webvh_url(did)
        if not url.startswith("https://"):
            raise DIDError("did:webvh must resolve over https")
        assert_public_host(url)
        result = did_webvh.resolve(did, timeout=timeout, fetcher=fetcher)
        return result if with_result else result["document"]
    from . import did_cn  # local import: did_cn imports this module's helpers
    if method in did_cn.METHODS:
        return did_cn.resolve(did, endpoint=endpoint, timeout=timeout, fetcher=fetcher)
    raise UnsupportedMethod(
        "did:%s has no published resolution rule in this build; supported: %s"
        % (method, ", ".join("did:" + m for m in SUPPORTED_METHODS + did_cn.METHODS)))



#: DID Core's five verification relationships. Table "DID document properties" marks
#: each as not required, so a document can declare a key and never say what it may be
#: used for -- and a consumer that ignores the relationships will happily verify a
#: signature with a key the document only approved for key agreement.
RELATIONSHIPS = ("authentication", "assertionMethod", "keyAgreement",
                 "capabilityInvocation", "capabilityDelegation")


def relationship_methods(document, purpose):
    """The methods a verification relationship names, split by how it names them.

    DID Core: "this method is *only* approved for authentication, it may not be used
    for any other proof purpose". The property "MUST be a set of one or more
    verification methods. Each verification method MAY be embedded or referenced" --
    so an entry is either a full method map or a DID URL pointing into
    `verificationMethod`. A reference that points at nothing is a defect in the
    document, not a key, and it comes back in `dangling` to be named rather than
    silently dropped.

    Returns `{"declared": bool, "ids": [...], "embedded": [maps], "dangling": [...]}`.
    """
    if purpose not in RELATIONSHIPS:
        raise DIDError("%r is not a verification relationship; one of: %s"
                       % (purpose, ", ".join(RELATIONSHIPS)))
    if not isinstance(document, dict):
        raise DIDError("DID document must be an object")
    if purpose not in document:
        return {"declared": False, "ids": [], "embedded": [], "dangling": []}
    subject = document.get("id")
    if not isinstance(subject, str):
        raise DIDError("DID document has no string id")
    entries = document.get(purpose)
    if isinstance(entries, (str, dict)):
        entries = [entries]
    if not isinstance(entries, list) or not entries:
        raise DIDError("%r must be a set of one or more verification methods, got %r"
                       % (purpose, entries))
    known = verification_method_ids(document)
    ids, embedded, dangling = [], [], []
    for entry in entries:
        if isinstance(entry, dict):
            kid = entry.get("id")
            if not isinstance(kid, str) or not kid:
                raise DIDError("%r holds an embedded method with no id" % (purpose,))
            embedded.append(entry)
            ids.append(resolve_method_id(subject, kid))
            continue
        if isinstance(entry, str) and entry:
            kid = resolve_method_id(subject, entry)
            ids.append(kid)
            if known and kid not in known:
                dangling.append(kid)
            continue
        raise DIDError("%r holds %r, which is neither a method map nor a DID URL"
                       % (purpose, entry))
    return {"declared": True, "ids": ids, "embedded": embedded, "dangling": dangling}


def document_controllers(document):
    """The DIDs a document says may also write in it.

    DID Core, `controller`: "The value of this property MUST be a string or a set of
    strings ... each string MUST conform to the rules in section 3.1" -- a DID, not a
    DID URL. Returning `[]` for an absent property is deliberate: "nobody else said"
    is not "others were refused", and a caller that treats the two the same will
    refuse documents that never claimed a delegate. A controller that names a key
    (`did:example:alice#key-2`) or a bare name (`alice.example`) is refused here
    rather than compared loosely later, because a loose comparison is how a
    substitution gets through.
    """
    if not isinstance(document, dict):
        raise DIDError("DID document must be an object")
    raw = document.get("controller")
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        raise DIDError("the document's controller is neither a string nor a set of strings")
    out = []
    for value in raw:
        if not isinstance(value, str):
            raise DIDError("a controller entry is %r, not a string" % (value,))
        base, fragment = split_did_url(value)
        if fragment is not None:
            raise DIDError("controller %r names a key, not a subject: the property takes "
                           "a DID, and a DID URL with a fragment names a verification "
                           "method inside the document" % (value,))
        parse(base)
        if base not in out:
            out.append(base)
    return out


def verification_method_owner(method):
    """The controller a verification method declares, or a refusal that says so.

    DID Core lists `controller` among the verification method properties with a MUST,
    so a method without one is a defect in the document and is named as such. The
    alternative -- treating "no controller" as "the document's subject" -- would
    invent an owner the document never wrote.
    """
    if not isinstance(method, dict):
        raise DIDError("verification method must be an object")
    owner = method.get("controller")
    if owner is None:
        raise DIDError("verification method %r declares no controller; the specification "
                       "requires one" % (method.get("id"),))
    if not isinstance(owner, str):
        raise DIDError("verification method %r has a controller of %r, not a string"
                       % (method.get("id"), owner))
    base, fragment = split_did_url(owner)
    if fragment is not None:
        raise DIDError("verification method %r is controlled by %r, which names a key "
                       "rather than a DID" % (method.get("id"), owner))
    parse(base)
    return base


def _assert_method_owned_by_document(document, method):
    """Refuse a key another DID controls: that key is that DID's, not this subject's.

    The document's own `controller` property is the only place a delegation can be
    declared, so a method owned by one of those DIDs is accepted and one owned by
    anybody else is not. This is not a policy on who *may* be a delegate; it is the
    narrow claim that this build will not perform a delegation nobody wrote down.
    """
    owner = verification_method_owner(method)
    subject = document.get("id") if isinstance(document, dict) else None
    if not isinstance(subject, str):
        raise DIDError("DID document has no string id, so no method can be attributed to it")
    allowed = [subject] + document_controllers(document)
    if owner not in allowed:
        raise DIDError("verification method %r is controlled by %r, which is neither the "
                       "document's subject (%r) nor one of its controllers (%s); a key "
                       "another DID controls is that DID's key, and using it here would "
                       "be a delegation the document does not declare"
                       % (method.get("id"), owner, subject,
                          ", ".join(allowed[1:]) or "none declared"))


def _uri_problem(value):
    """RFC 3986 says a URI starts with a scheme; "example.com/msg" is a reference.

    DID Core asks for URIs in the `service` property, and a string that only looks
    like a host is the failure worth catching: a caller that concatenates it onto
    something else silently builds the wrong address.
    """
    if not isinstance(value, str) or not value:
        return "is not a non-empty string"
    head = value.split(":", 1)[0]
    if ":" not in value or not head or not head[0].isalpha():
        return "carries no scheme, so it is a relative reference rather than a URI"
    if any(c in head for c in " /?#"):
        return "has a scheme that is not RFC 3986 shaped"
    return None


def _service_id(document, raw):
    if not isinstance(raw, str) or not raw:
        raise DIDError("a service id is a non-empty string, got %r" % (raw,))
    if raw.startswith("#"):
        subject = document.get("id")
        if not isinstance(subject, str):
            raise DIDError("the document has no string id, so a relative service id "
                           "(%r) cannot be resolved" % (raw,))
        return subject + raw
    problem = _uri_problem(raw)
    if problem:
        raise DIDError("service id %r %s" % (raw, problem))
    return raw


def _service_types(raw, sid):
    if isinstance(raw, str):
        entries = [raw]
    elif isinstance(raw, list):
        entries = raw
    else:
        raise DIDError("service %r has a type of %r; the specification allows a string "
                       "or a set of strings" % (sid, type(raw).__name__))
    if not entries:
        raise DIDError("service %r has an empty type set; the specification says a "
                       "string or a set of strings" % (sid,))
    for entry in entries:
        if not isinstance(entry, str) or not entry:
            raise DIDError("service %r has a type entry of %r, not a non-empty string"
                           % (sid, entry))
    return entries


def _service_endpoints(raw, sid):
    """An endpoint is a URI, a map, or a set of those. Anything else is refused."""
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, str):
        problem = _uri_problem(raw)
        if problem:
            raise DIDError("service %r has a serviceEndpoint %r that %s" % (sid, raw, problem))
        return [raw]
    if isinstance(raw, list):
        if not raw:
            raise DIDError("service %r has an empty serviceEndpoint set; the "
                           "specification says one or more" % (sid,))
        out = []
        for entry in raw:
            if isinstance(entry, dict):
                out.append(entry)
            elif isinstance(entry, str):
                problem = _uri_problem(entry)
                if problem:
                    raise DIDError("service %r has a serviceEndpoint entry %r that %s"
                                   % (sid, entry, problem))
                out.append(entry)
            else:
                raise DIDError("service %r has a serviceEndpoint entry of %r; a set holds "
                               "strings and maps" % (sid, type(entry).__name__))
        return out
    raise DIDError("service %r has a serviceEndpoint of %r; the specification allows a URI, "
                   "a map, or a set of those" % (sid, type(raw).__name__))


def services(document):
    """The services a document advertises, each one checked against the rules.

    DID Core: "Each service map MUST contain id, type, and serviceEndpoint". And for
    the id: "A conforming consumer MUST produce an error if it detects multiple service
    entries with the same id" -- which is the one that matters most here, because two
    entries under one name hand the caller whichever endpoint a dict lookup happened to
    keep, and nothing in the document says which one is the lie.

    Returns a list of `{"id": absolute, "type": [..], "serviceEndpoint": [...]}` in the
    document's order. An absent `service` property returns `[]`: "advertises nothing" is
    not "advertises something broken".
    """
    if not isinstance(document, dict):
        raise DIDError("DID document must be an object")
    raw = document.get("service")
    if raw is None:
        return []
    if isinstance(raw, dict):
        raise DIDError("the service property is a set of services, but this document "
                       "gives one map; wrap it in an array, because a single map cannot "
                       "be told apart from a malformed entry")
    if not isinstance(raw, list):
        raise DIDError("the service property is %r, not a set of services"
                       % (type(raw).__name__,))
    out, seen = [], {}
    for entry in raw:
        if not isinstance(entry, dict):
            raise DIDError("a service entry is %r, not a map" % (type(entry).__name__,))
        for field in ("id", "type", "serviceEndpoint"):
            if field not in entry:
                raise DIDError("a service entry %s; the specification says each service "
                               "map MUST contain id, type, and serviceEndpoint"
                               % ("has no " + field if field != "serviceEndpoint"
                                  else "has no serviceEndpoint"))
        sid = _service_id(document, entry.get("id"))
        if sid in seen:
            raise DIDError("two service entries share the id %r (endpoints %r and %r); a "
                           "consumer must produce an error rather than pick one"
                           % (sid, seen[sid], entry.get("serviceEndpoint")))
        seen[sid] = entry.get("serviceEndpoint")
        out.append({"id": sid,
                    "type": _service_types(entry.get("type"), sid),
                    "serviceEndpoint": _service_endpoints(entry.get("serviceEndpoint"), sid)})
    return out


def service_endpoints(document, type=None):
    """The endpoints of every service whose type set names `type` (or all of them).

    A filter that matches nothing returns `[]`, which is the honest answer: this
    document never offered that kind of service. It is not the same as a document with
    no `service` property, and callers that need to tell those apart call `services()`.
    """
    entries = services(document)
    if type is None:
        chosen = entries
    else:
        chosen = [e for e in entries if type in e["type"]]
    out = []
    for entry in chosen:
        out.extend(entry["serviceEndpoint"])
    return out


def document_ed25519_key(document, fragment=None, purpose=None, allow_foreign_controller=False):
    """Return (public_key_bytes, verification_method_id) from a DID document.

    The returned id is absolute: a relative `#key-1` is resolved against the document
    id, because a caller comparing it against a seal's `kid` needs the name the DID
    actually has. With `fragment`, only that method is considered -- a DID URL that
    names `#key-2` must not quietly return `#key-1`.

    With `purpose` (one of `RELATIONSHIPS`), only methods that relationship names are
    considered. Without it the old behaviour stands -- every method in the document --
    because that is what every existing caller does, and the widening is opt-in.
    """
    if not isinstance(document, dict):
        raise DIDError("DID document must be an object")
    methods = document.get("verificationMethod")
    if isinstance(methods, dict):
        methods = [methods]
    if methods is None:
        methods = []
    if not isinstance(methods, list):
        raise DIDError("DID document's verificationMethod is not an array")
    subject = document.get("id")
    allowed = None
    if purpose is not None:
        named = relationship_methods(document, purpose)
        if not named["declared"]:
            raise DIDError("the document declares no %r relationship, so no key here is "
                           "approved for %s; listing a key is not approving a purpose"
                           % (purpose, purpose))
        if named["dangling"]:
            raise DIDError("%r references %s, which verificationMethod does not declare"
                           % (purpose, ", ".join(named["dangling"])))
        allowed = set(named["ids"])
        methods = list(methods) + list(named["embedded"])
    def _accept(method, kid, key):
        """Hand the key back only once its owner is the document's own."""
        if not allow_foreign_controller:
            _assert_method_owned_by_document(document, method)
        return key, kid

    candidates = 0
    for method in methods:
        if not isinstance(method, dict):
            continue
        raw_kid = method.get("id")
        kid = resolve_method_id(subject, raw_kid) if isinstance(raw_kid, str) else raw_kid
        if allowed is not None and kid not in allowed:
            continue
        if fragment is not None and (not isinstance(kid, str)
                                     or not kid.endswith("#" + fragment)):
            continue
        candidates += 1
        multibase = method.get("publicKeyMultibase")
        if multibase:
            prefix, raw = _multibase_decode(multibase)
            if prefix == _ED25519_MULTICODEC and len(raw) == 32:
                return _accept(method, kid, raw)
            continue
        jwk = method.get("publicKeyJwk")
        if isinstance(jwk, dict) and jwk.get("kty") == "OKP" \
                and jwk.get("crv") == "Ed25519":
            raw = _b64url_decode(jwk.get("x"))
            if len(raw) == 32:
                return _accept(method, kid, raw)
            continue
        hex_key = method.get("publicKeyHex")
        if isinstance(hex_key, str) and len(hex_key) == 64:
            try:
                return _accept(method, kid, bytes.fromhex(hex_key))
            except ValueError:
                continue
    if candidates and (purpose is not None or fragment is not None):
        why = ("the %r relationship" % (purpose,) if purpose is not None
               else "the fragment %r" % (fragment,))
        raise DIDError("%s names %d method(s), none of which carry a usable Ed25519 key"
                       % (why, candidates))
    if fragment is not None:
        raise DIDError("the fragment %r names no verification method in this document"
                       % (fragment,))
    raise DIDError("no usable Ed25519 verification method in DID document")


def resolve_ed25519_key(did, timeout=10, fetcher=None, endpoint=None, purpose=None,
                        allow_foreign_controller=False):
    """Resolve a DID (or DID URL with a fragment) and return (public_key, kid).

    `purpose` restricts the key to one verification relationship, so a caller that
    means "the key that may authenticate this DID" cannot be handed a key the document
    listed only for key agreement.
    """
    base, fragment = split_did_url(did)
    return document_ed25519_key(resolve(did, timeout=timeout, fetcher=fetcher,
                                        endpoint=endpoint), fragment=fragment,
                                purpose=purpose,
                                allow_foreign_controller=allow_foreign_controller)


def verify_seal_with_did(did, identity, manifest, sig_b64, lifecycle=None,
                         timeout=10, fetcher=None):
    """Verify a UIBC Ed25519 seal against the key published by `did`.

    Returns (ok, kid). `ok=False` also covers an unresolvable or keyless DID --
    callers that need to tell the cases apart should call
    resolve_ed25519_key() themselves first.
    """
    public_key, kid = resolve_ed25519_key(did, timeout=timeout, fetcher=fetcher)
    return signing.ed_seal_verify(public_key, identity, manifest, sig_b64,
                                  lifecycle=lifecycle), kid

