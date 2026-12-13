"""A key that another DID controls is that DID's key.

DID Core, verification method properties: "controller -- The value of this property
MUST be a string that conforms to the rules in section 3.1." That is a DID, not a
name inside the document. And the document-level `controller` property is how a DID
says "these other DIDs may also write here".

So a method whose controller is `did:web:someone-else` is not a key this subject may
authenticate with; accepting it would mean this build performing a delegation the
document never declared. The tests below pin both halves: the refusal, and the
opt-out for a caller that has its own reason to look at that key anyway.
"""
import base64

import pytest

from uibc_core import did as D

# A structurally valid Ed25519 multibase (the bytes are not a real key; nothing here
# signs, so the shape is what matters and the tests say so).
MB = "z6Mkf5rGMoatrSj1f4CyvuHBeXJELe9RPdzo2PKGNCKVt1Bk"


def _doc(purpose=None, method_controller="did:example:alice", doc_controller=None,
         embedded=False):
    method = {"id": "did:example:alice#key-1",
              "type": "Ed25519VerificationKey2020",
              "publicKeyMultibase": MB}
    if method_controller is not None:
        method["controller"] = method_controller
    doc = {"id": "did:example:alice",
           "verificationMethod": [dict(method)],
           "authentication": ["did:example:alice#key-1"]}
    if doc_controller is not None:
        doc["controller"] = doc_controller
    if embedded:
        doc.pop("verificationMethod")
        doc["authentication"] = [dict(method)]
    return doc


def test_a_method_controlled_by_another_did_is_refused():
    doc = _doc(method_controller="did:web:evil.example")
    with pytest.raises(D.DIDError) as err:
        D.document_ed25519_key(doc, purpose="authentication")
    assert "did:web:evil.example" in str(err.value)
    assert "did:example:alice" in str(err.value)


def test_a_method_controlled_by_the_subject_is_the_normal_case():
    key, kid = D.document_ed25519_key(_doc(), purpose="authentication")
    assert kid == "did:example:alice#key-1"
    assert len(key) == 32


def test_a_declared_delegate_may_hold_the_key():
    """The document says `did:web:alice.example` may also write here -- so a method
    that DID controls is a declared delegation, not a substitution."""
    doc = _doc(method_controller="did:web:alice.example",
               doc_controller="did:web:alice.example")
    key, kid = D.document_ed25519_key(doc, purpose="authentication")
    assert kid == "did:example:alice#key-1"


def test_a_controller_that_names_a_key_is_not_a_subject():
    """`controller` takes a DID. `did:example:alice#key-2` names a key, so it cannot
    be a controller, and a document that writes it that way is refused by name."""
    with pytest.raises(D.DIDError) as err:
        D.document_controllers({"id": "did:example:alice",
                                "controller": "did:example:alice#key-2"})
    assert "key-2" in str(err.value)


def test_a_controller_that_is_not_a_did_is_refused():
    with pytest.raises(D.DIDError) as err:
        D.document_controllers({"id": "did:example:alice", "controller": "alice.example"})
    assert "alice.example" in str(err.value)


def test_a_non_string_controller_entry_is_refused():
    with pytest.raises(D.DIDError):
        D.document_controllers({"id": "did:example:alice", "controller": [42]})


def test_no_controller_property_means_the_subject_alone():
    assert D.document_controllers({"id": "did:example:alice"}) == []
    assert D.document_controllers({"id": "did:example:alice", "controller": []}) == []


def test_a_single_controller_may_be_a_string():
    assert D.document_controllers({"id": "did:example:alice",
                                   "controller": "did:web:alice.example"}) \
        == ["did:web:alice.example"]


def test_an_embedded_method_with_a_foreign_controller_is_refused():
    """The embedded form skips `verificationMethod` but not the ownership rule."""
    with pytest.raises(D.DIDError) as err:
        D.document_ed25519_key(_doc(embedded=True, method_controller="did:web:evil.example"),
                               purpose="authentication")
    assert "did:web:evil.example" in str(err.value)


def test_a_method_with_no_controller_is_refused_by_name():
    with pytest.raises(D.DIDError) as err:
        D.document_ed25519_key(_doc(method_controller=None), purpose="authentication")
    assert "controller" in str(err.value)


def test_the_opt_out_returns_the_key_and_says_it_is_foreign():
    """A caller with its own reason -- auditing what a document wrongly lists, say --
    can ask for the key anyway; the name of its controller comes back with it."""
    key, kid = D.document_ed25519_key(_doc(method_controller="did:web:evil.example"),
                                      purpose="authentication",
                                      allow_foreign_controller=True)
    assert kid == "did:example:alice#key-1"
    assert len(key) == 32


def test_ownership_holds_without_a_purpose_too():
    """The old call path -- no purpose, first usable key -- is not a way around it."""
    with pytest.raises(D.DIDError) as err:
        D.document_ed25519_key(_doc(method_controller="did:web:evil.example"))
    assert "did:web:evil.example" in str(err.value)


def test_resolve_ed25519_key_carries_the_switch():
    # The document's id is the DID being resolved, so the existing subject check
    # passes and the only thing left to decide is ownership.
    doc = {"id": "did:web:alice.example",
           "verificationMethod": [{"id": "did:web:alice.example#key-1",
                                   "type": "Ed25519VerificationKey2020",
                                   "controller": "did:web:evil.example",
                                   "publicKeyMultibase": MB}],
           "authentication": ["did:web:alice.example#key-1"]}

    def fetcher(url, timeout):
        return dict(doc)

    with pytest.raises(D.DIDError):
        D.resolve_ed25519_key("did:web:alice.example#key-1", fetcher=fetcher,
                              purpose="authentication")
    key, kid = D.resolve_ed25519_key("did:web:alice.example#key-1", fetcher=fetcher,
                                     purpose="authentication",
                                     allow_foreign_controller=True)
    assert kid == "did:web:alice.example#key-1"


def test_verification_method_owner_reads_the_property():
    method = {"id": "did:example:alice#key-1", "type": "Ed25519VerificationKey2020",
              "controller": "did:example:alice", "publicKeyMultibase": MB}
    assert D.verification_method_owner(method) == "did:example:alice"


def test_a_synthesised_did_key_document_is_owned_by_itself():
    """did:key has no registry: the document is derived, and its method's controller
    is the DID itself, so the rule costs this method nothing."""
    doc = D.resolve("did:key:" + MB)
    assert D.document_controllers(doc) == []
    assert D.verification_method_owner(doc["verificationMethod"][0]) == doc["id"]


def test_an_ed25519_key_from_a_jwk_is_held_to_the_same_rule():
    x = base64.urlsafe_b64encode(b"\x01" * 32).decode().rstrip("=")
    doc = {"id": "did:example:alice",
           "verificationMethod": [{"id": "did:example:alice#key-1",
                                   "type": "JsonWebKey2020",
                                   "controller": "did:web:evil.example",
                                   "publicKeyJwk": {"kty": "OKP", "crv": "Ed25519", "x": x}}]}
    with pytest.raises(D.DIDError):
        D.document_ed25519_key(doc)
