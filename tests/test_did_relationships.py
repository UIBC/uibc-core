"""DID Core's verification relationships: a key listed is not a purpose approved.

The document properties table marks all five relationships optional, so a document can
list a key under `keyAgreement` and never say what it may be used to prove. Before this
round `document_ed25519_key()` read only `verificationMethod` and returned the first
usable Ed25519 key -- which meant a key the document approved *only* for key agreement
could be used to verify a signature, and an embedded method (the form DID Core explicitly
allows: "this method is *only* approved for authentication, it may not be used for any
other proof purpose, so its full description is embedded here") was refused outright,
because no `verificationMethod` array existed.

Quotes from <https://www.w3.org/TR/did-core/> (fetched 2026-12-13).
"""
import unittest

from uibc_core.did import DIDError
from uibc_core import did as didmod

ED = "z6MkiTBz1ymuepAQ4HEHYSF1H8quG5GLVVQR3djdX3mDooWp"
SUBJECT = "did:web:example.com"


def _doc(**relationships):
    document = {"id": SUBJECT,
                "verificationMethod": [
                    {"id": "#agree", "type": "X25519KeyAgreementKey2020",
                     "controller": SUBJECT, "publicKeyMultibase": "z6LSh"},
                    {"id": "#sign", "type": "Ed25519VerificationKey2020",
                     "controller": SUBJECT, "publicKeyMultibase": ED}]}
    document.update(relationships)
    return document


class TestTheRelationshipTable(unittest.TestCase):
    def test_only_the_five_names_are_relationships(self):
        self.assertEqual(len(didmod.RELATIONSHIPS), 5)
        with self.assertRaises(DIDError) as caught:
            didmod.relationship_methods({"id": SUBJECT}, "signing")
        self.assertIn("not a verification relationship", str(caught.exception))

    def test_an_absent_relationship_is_not_an_empty_one(self):
        named = didmod.relationship_methods({"id": SUBJECT}, "authentication")
        self.assertFalse(named["declared"])
        self.assertEqual(named["ids"], [])

    def test_references_are_resolved_and_listed(self):
        named = didmod.relationship_methods(_doc(authentication=["#sign"]),
                                           "authentication")
        self.assertTrue(named["declared"])
        self.assertEqual(named["ids"], [SUBJECT + "#sign"])
        self.assertEqual(named["dangling"], [])

    def test_a_reference_to_nothing_is_a_defect_and_is_named(self):
        named = didmod.relationship_methods(_doc(authentication=["#key-9"]),
                                           "authentication")
        self.assertEqual(named["dangling"], [SUBJECT + "#key-9"])

    def test_an_embedded_method_counts_as_a_method(self):
        embedded = {"id": SUBJECT + "#only-auth", "type": "Ed25519VerificationKey2020",
                    "controller": SUBJECT, "publicKeyMultibase": ED}
        named = didmod.relationship_methods({"id": SUBJECT, "authentication": [embedded]},
                                           "authentication")
        self.assertEqual(named["ids"], [SUBJECT + "#only-auth"])
        self.assertEqual(len(named["embedded"]), 1)

    def test_an_empty_relationship_is_refused(self):
        """"If present, the associated value MUST be a set of one or more"."""
        with self.assertRaises(DIDError) as caught:
            didmod.relationship_methods(_doc(authentication=[]), "authentication")
        self.assertIn("one or more", str(caught.exception))


class TestThePurposeRestrictsTheKey(unittest.TestCase):
    def test_without_a_purpose_the_old_behaviour_stands(self):
        """Opt-in, because that is what every existing caller does."""
        key, kid = didmod.document_ed25519_key(_doc())
        self.assertEqual(kid, SUBJECT + "#sign")
        self.assertEqual(len(key), 32)

    def test_a_purpose_the_document_never_declared_is_refused(self):
        """"listing a key is not approving a purpose" -- the reading this round adds."""
        with self.assertRaises(DIDError) as caught:
            didmod.document_ed25519_key(_doc(), purpose="authentication")
        self.assertIn("declares no 'authentication' relationship", str(caught.exception))

    def test_only_the_named_key_is_returned(self):
        key, kid = didmod.document_ed25519_key(
            _doc(authentication=["#sign"], keyAgreement=["#agree"]),
            purpose="authentication")
        self.assertEqual(kid, SUBJECT + "#sign")
        self.assertEqual(len(key), 32)

    def test_a_key_only_approved_for_key_agreement_cannot_authenticate(self):
        """The defect this round exists for: the document lists a signature key, but
        approves it for key agreement only."""
        document = _doc(keyAgreement=["#sign"])
        with self.assertRaises(DIDError) as caught:
            didmod.document_ed25519_key(document, purpose="authentication")
        self.assertIn("declares no 'authentication' relationship", str(caught.exception))

    def test_a_relationship_naming_a_key_of_another_shape_is_reported(self):
        document = _doc(authentication=["#agree"])
        with self.assertRaises(DIDError) as caught:
            didmod.document_ed25519_key(document, purpose="authentication")
        self.assertIn("none of which carry a usable", str(caught.exception))

    def test_a_dangling_reference_stops_the_selection_rather_than_being_skipped(self):
        document = _doc(authentication=["#key-9"])
        with self.assertRaises(DIDError) as caught:
            didmod.document_ed25519_key(document, purpose="authentication")
        self.assertIn("does not declare", str(caught.exception))

    def test_an_embedded_authentication_method_is_usable_with_no_registry_at_all(self):
        embedded = {"id": SUBJECT + "#only-auth", "type": "Ed25519VerificationKey2020",
                    "controller": SUBJECT, "publicKeyMultibase": ED}
        document = {"id": SUBJECT, "authentication": [embedded]}
        key, kid = didmod.document_ed25519_key(document, purpose="authentication")
        self.assertEqual(kid, SUBJECT + "#only-auth")
        self.assertEqual(len(key), 32)

    def test_purpose_and_fragment_combine(self):
        document = {"id": SUBJECT, "verificationMethod": [
            {"id": "#one", "type": "Ed25519VerificationKey2020", "controller": SUBJECT,
             "publicKeyMultibase": ED},
            {"id": "#two", "type": "Ed25519VerificationKey2020", "controller": SUBJECT,
             "publicKeyMultibase": ED}],
            "assertionMethod": ["#two"]}
        key, kid = didmod.document_ed25519_key(document, fragment="two",
                                              purpose="assertionMethod")
        self.assertEqual(kid, SUBJECT + "#two")
        self.assertEqual(len(key), 32)

    def test_a_fragment_outside_the_named_relationship_is_refused(self):
        document = {"id": SUBJECT, "verificationMethod": [
            {"id": "#one", "type": "Ed25519VerificationKey2020", "controller": SUBJECT,
             "publicKeyMultibase": ED},
            {"id": "#two", "type": "Ed25519VerificationKey2020", "controller": SUBJECT,
             "publicKeyMultibase": ED}],
            "assertionMethod": ["#two"]}
        with self.assertRaises(DIDError):
            didmod.document_ed25519_key(document, fragment="one",
                                        purpose="assertionMethod")

    def test_resolve_ed25519_key_passes_the_purpose_through(self):
        def fetcher(url, timeout):
            return _doc(authentication=["#sign"])

        key, kid = didmod.resolve_ed25519_key(SUBJECT, fetcher=fetcher,
                                              purpose="authentication")
        self.assertEqual(kid, SUBJECT + "#sign")
        self.assertEqual(len(key), 32)


if __name__ == "__main__":
    unittest.main()
