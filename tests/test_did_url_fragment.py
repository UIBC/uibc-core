"""A DID URL is a name this build could mangle but not read.

DID Core v1.0 gives DID URLs an ABNF:
``did-url = did path-abempty [ "?" query ] [ "#" fragment ]``.

Before this round the identifier regex accepted ``#`` inside the method-specific id,
so ``did:web:example.com#key-1`` parsed as method ``web`` with the id
``example.com#key-1`` -- and ``did_web_url()`` built
``https://example.com#key-1/.well-known/did.json``, a fragment fused into a hostname.
The tests below are the readings: separation, refusal of the parts this build does not
resolve, relative verification-method ids resolved against the document, and a fragment
that actually selects the key it names instead of the first usable one.
"""
import unittest

from uibc_core import did as didmod
from uibc_core.did import DIDError


def _owned(document):
    """Fill in the controller DID Core requires on every verification method.

    The fixtures below were written before this build read that property, so they
    omitted it; the omission is exactly what the new rule refuses, and the fix
    belongs in the fixture rather than in the rule.
    """
    for method in document.get("verificationMethod", []):
        method.setdefault("controller", document["id"])
    return document


def _document(subject="did:web:example.com", ids=("#key-1",), extra=None):
    methods = []
    for kid in ids:
        methods.append({"id": kid, "type": "Ed25519VerificationKey2020",
                        "publicKeyMultibase": "z" + "6MkiTBz1ymuepAQ4HEHYSF1H8quG5GLVVQR3djdX3mDooWp"[1:]})
    document = {"id": subject, "verificationMethod": methods}
    if extra:
        document.update(extra)
    return _owned(document)


class TestTheSplit(unittest.TestCase):
    def test_a_fragment_is_separated(self):
        self.assertEqual(didmod.split_did_url("did:web:example.com#key-1"),
                         ("did:web:example.com", "key-1"))

    def test_a_bare_did_has_no_fragment(self):
        self.assertEqual(didmod.split_did_url("did:key:z6MkiT"), ("did:key:z6MkiT", None))

    def test_a_query_is_refused_and_says_why(self):
        with self.assertRaises(DIDError) as caught:
            didmod.split_did_url("did:web:example.com?service=agent")
        self.assertIn("query", str(caught.exception))

    def test_a_path_is_refused_and_says_why(self):
        with self.assertRaises(DIDError) as caught:
            didmod.split_did_url("did:web:example.com/agent/1")
        self.assertIn("path", str(caught.exception))

    def test_an_empty_fragment_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.split_did_url("did:web:example.com#")

    def test_two_fragments_are_refused(self):
        with self.assertRaises(DIDError):
            didmod.split_did_url("did:web:example.com#a#b")

    def test_a_space_in_the_fragment_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.split_did_url("did:web:example.com#key 1")


class TestTheUrlBuildersNoLongerFuseTheFragmentIntoTheHost(unittest.TestCase):
    def test_the_old_mangling_is_gone(self):
        """The reading this round started from, kept as a test: the fragment used to
        land inside the hostname."""
        self.assertEqual(didmod.did_web_url("did:web:example.com"),
                         "https://example.com/.well-known/did.json")
        with self.assertRaises(DIDError) as caught:
            didmod.did_web_url("did:web:example.com#key-1")
        self.assertIn("not a document to fetch", str(caught.exception))

    def test_a_path_form_still_builds_a_path_url(self):
        self.assertEqual(didmod.did_web_url("did:web:example.com:user:alice"),
                         "https://example.com/user/alice/did.json")

    def test_a_port_form_still_builds_a_port_url(self):
        self.assertEqual(didmod.did_web_url("did:web:example.com%3A8443"),
                         "https://example.com:8443/.well-known/did.json")


class TestRelativeMethodIdsAreResolved(unittest.TestCase):
    def test_a_relative_id_becomes_absolute(self):
        self.assertEqual(didmod.resolve_method_id("did:web:example.com", "#key-1"),
                         "did:web:example.com#key-1")

    def test_an_absolute_id_is_left_alone(self):
        self.assertEqual(didmod.resolve_method_id("did:web:example.com",
                                                 "did:web:other.example#k"),
                         "did:web:other.example#k")

    def test_the_document_lists_absolute_ids(self):
        self.assertEqual(didmod.verification_method_ids(_document()),
                         ["did:web:example.com#key-1"])

    def test_a_document_without_a_subject_still_lists_nothing_it_cannot_resolve(self):
        with self.assertRaises(DIDError):
            didmod.verification_method_ids({"verificationMethod": [{"id": "#k"}]})


class TestTheFragmentSelectsTheKeyItNames(unittest.TestCase):
    def setUp(self):
        # two methods, the second one the interesting key
        ed = "z6MkiTBz1ymuepAQ4HEHYSF1H8quG5GLVVQR3djdX3mDooWp"
        self.document = {
            "id": "did:web:example.com",
            "verificationMethod": [
                {"id": "#key-1", "type": "X25519KeyAgreementKey2020",
                 "publicKeyMultibase": "z6LSh"},
                {"id": "#key-2", "type": "Ed25519VerificationKey2020",
                 "publicKeyMultibase": ed},
            ],
        }
        _owned(self.document)

    def test_without_a_fragment_the_first_usable_key_wins(self):
        key, kid = didmod.document_ed25519_key(self.document)
        self.assertEqual(kid, "did:web:example.com#key-2")
        self.assertEqual(len(key), 32)

    def test_a_fragment_that_names_the_second_key_returns_the_second_key(self):
        key, kid = didmod.document_ed25519_key(self.document, fragment="key-2")
        self.assertEqual(kid, "did:web:example.com#key-2")
        self.assertEqual(len(key), 32)

    def test_a_fragment_that_names_a_non_ed25519_key_is_refused_not_silently_skipped(self):
        with self.assertRaises(DIDError) as caught:
            didmod.document_ed25519_key(self.document, fragment="key-1")
        self.assertIn("none of which carry a usable", str(caught.exception))

    def test_a_fragment_that_names_nothing_is_refused(self):
        with self.assertRaises(DIDError) as caught:
            didmod.document_ed25519_key(self.document, fragment="key-9")
        self.assertIn("names no verification method", str(caught.exception))

    def test_resolve_validates_the_fragment_against_the_fetched_document(self):
        calls = []

        def fetcher(url, timeout):
            calls.append(url)
            return _owned({"id": "did:web:example.com",
                           "verificationMethod": [{"id": "#key-2",
                                                   "type": "Ed25519VerificationKey2020",
                                                   "publicKeyMultibase":
                                                       "z6MkiTBz1ymuepAQ4HEHYSF1H8quG5GLVVQR3djdX3mDooWp"}]})

        document = didmod.resolve("did:web:example.com#key-2", fetcher=fetcher)
        self.assertEqual(document["id"], "did:web:example.com")
        # one fetch, and the URL the fragment did NOT corrupt
        self.assertEqual(calls, ["https://example.com/.well-known/did.json"])

    def test_resolve_refuses_a_fragment_the_document_does_not_declare(self):
        def fetcher(url, timeout):
            return _owned({"id": "did:web:example.com",
                           "verificationMethod": [{"id": "#key-1", "type": "Ed25519",
                                                   "publicKeyMultibase": "z6MkiT"}]})

        with self.assertRaises(DIDError) as caught:
            didmod.resolve("did:web:example.com#key-2", fetcher=fetcher)
        self.assertIn("does not declare", str(caught.exception))

    def test_resolve_ed25519_key_carries_the_fragment_through(self):
        def fetcher(url, timeout):
            return _owned({"id": "did:web:example.com",
                           "verificationMethod": [
                               {"id": "#key-1", "type": "Ed25519",
                                "publicKeyMultibase": "z6MkiT"},
                               {"id": "#key-2", "type": "Ed25519",
                                "publicKeyMultibase":
                                    "z6MkiTBz1ymuepAQ4HEHYSF1H8quG5GLVVQR3djdX3mDooWp"}]})

        key, kid = didmod.resolve_ed25519_key("did:web:example.com#key-2", fetcher=fetcher)
        self.assertEqual(kid, "did:web:example.com#key-2")
        self.assertEqual(len(key), 32)


if __name__ == "__main__":
    unittest.main()
