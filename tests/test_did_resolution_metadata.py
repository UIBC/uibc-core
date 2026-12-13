"""A resolution that fails is supposed to say why, in a field, as a keyword.

DID Core 7.1 makes resolution return three things: the document, the resolution
metadata, and the document metadata. 7.1.2 fixes the error contract: `error` "is
REQUIRED when there is an error in the resolution process", its "value MUST be a
single keyword ASCII string", and the specification names three common values --
`invalidDid`, `notFound`, `representationNotSupported`. It also says `contentType`
"MUST NOT be present if the resolve function was called".

Before this round a failure was a `DIDError` with a prose message and nothing a
program could branch on, and there was no triple at all. The tests below are the
readings: the three parts present and the third one honest (empty, not a made-up
timestamp), the three codes for the three cases the specification covers, no
`contentType` in a resolve result, and the two cases no common value covers --
a DID URL with a path, and a document that was found and then failed its checks --
raised rather than mislabelled.
"""
import unittest
import urllib.error

from uibc_core import did as didmod
from uibc_core.did import DIDError

KEY = "did:key:z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK"
WEB = "did:web:alice.example"


def _web_document(did=WEB, key="#key-1"):
    return {
        "@context": ["https://www.w3.org/ns/did/v1"],
        "id": did,
        "verificationMethod": [{
            "id": did + key,
            "type": "Ed25519VerificationKey2020",
            "controller": did,
            "publicKeyMultibase": "z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK",
        }],
    }


def _fetcher(document):
    def fetch(url, timeout):
        return document
    return fetch


class ResolutionTripleTest(unittest.TestCase):
    def test_a_successful_resolution_returns_three_parts(self):
        result = didmod.resolve_with_metadata(KEY)
        self.assertTrue(result.ok)
        self.assertIsNone(result.error)
        self.assertEqual(sorted(result.as_dict()),
                         ["didDocument", "didDocumentMetadata", "didResolutionMetadata"])
        self.assertIsInstance(result.did_document_metadata, dict)

    def test_resolution_metadata_carries_no_content_type(self):
        # 7.1.2: `contentType` "MUST NOT be present if the resolve function was called".
        result = didmod.resolve_with_metadata(KEY)
        self.assertNotIn("contentType", result.did_resolution_metadata)
        self.assertNotIn("contentType", result.as_dict()["didResolutionMetadata"])

    def test_the_metadata_is_empty_rather_than_invented(self):
        # 7.1.3 says `created`/`updated` SHOULD be there, and no rule here knows one.
        # An empty object says "nothing recorded"; a timestamp would say something false.
        result = didmod.resolve_with_metadata(KEY)
        self.assertEqual(result.did_document_metadata, {})
        self.assertEqual(result.did_resolution_metadata, {})

    def test_a_web_document_resolves_through_the_injected_fetcher(self):
        result = didmod.resolve_with_metadata(WEB, fetcher=_fetcher(_web_document()))
        self.assertTrue(result.ok)
        self.assertEqual(result.did_document["id"], WEB)

    def test_the_three_error_values_are_the_ones_the_spec_names(self):
        self.assertEqual(didmod.DID_RESOLUTION_ERRORS,
                         ("invalidDid", "notFound", "representationNotSupported"))


class InvalidDidTest(unittest.TestCase):
    def test_a_string_that_is_not_a_did_is_invalid_did(self):
        for text in ("did:example", "", "not-a-did", "did:Example:123",
                     "did:key:", KEY + "#", "did:web:a b"):
            with self.subTest(text=text):
                result = didmod.resolve_with_metadata(text)
                self.assertEqual(result.error, "invalidDid")
                self.assertFalse(result.ok)
                self.assertIsNone(result.did_document)

    def test_an_error_result_carries_no_document_key_at_all(self):
        payload = didmod.resolve_with_metadata("did:example").as_dict()
        self.assertNotIn("didDocument", payload)
        self.assertEqual(sorted(payload),
                         ["didDocumentMetadata", "didResolutionMetadata"])

    def test_the_error_value_is_one_ascii_keyword(self):
        for text in ("did:example", "did:ion:abc"):
            with self.subTest(text=text):
                error = didmod.resolve_with_metadata(text).error
                self.assertIn(error, didmod.DID_RESOLUTION_ERRORS)
                self.assertTrue(error.isascii())
                self.assertNotIn(" ", error)


class NotFoundTest(unittest.TestCase):
    def test_a_method_with_no_resolution_rule_is_not_found(self):
        result = didmod.resolve_with_metadata("did:ion:EiDahaOGH-liLLdDtTxEAdc8i-cfCz-WUcQdRJheMVNn3A")
        self.assertEqual(result.error, "notFound")
        self.assertEqual(result.did_resolution_metadata["error"], "notFound")

    def test_a_transport_failure_is_not_found_and_says_so(self):
        def fetch(url, timeout):
            raise urllib.error.URLError("name resolution failed")
        result = didmod.resolve_with_metadata(WEB, fetcher=fetch)
        self.assertEqual(result.error, "notFound")
        self.assertIn("could not be obtained", result.did_resolution_metadata["uibcDetail"])

    def test_a_404_is_not_found(self):
        def fetch(url, timeout):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        self.assertEqual(didmod.resolve_with_metadata(WEB, fetcher=fetch).error,
                         "notFound")

    def test_a_fragment_the_document_does_not_declare_is_not_found(self):
        result = didmod.resolve_with_metadata(WEB + "#other",
                                              fetcher=_fetcher(_web_document()))
        self.assertEqual(result.error, "notFound")
        self.assertIn("#key-1", result.did_resolution_metadata["uibcDetail"])

    def test_a_fragment_the_document_does_declare_resolves(self):
        result = didmod.resolve_with_metadata(WEB + "#key-1",
                                              fetcher=_fetcher(_web_document()))
        self.assertTrue(result.ok)


class RepresentationTest(unittest.TestCase):
    def test_json_ld_is_refused_because_nothing_here_processes_a_context(self):
        result = didmod.resolve_with_metadata(KEY, accept="application/did+ld+json")
        self.assertEqual(result.error, "representationNotSupported")
        self.assertIsNone(result.did_document)

    def test_plain_json_is_refused(self):
        self.assertEqual(didmod.resolve_with_metadata(KEY, accept="application/json").error,
                         "representationNotSupported")

    def test_the_supported_representation_is_accepted(self):
        self.assertTrue(didmod.resolve_with_metadata(KEY, accept="application/did+json").ok)

    def test_media_type_parameters_are_ignored_when_comparing(self):
        result = didmod.resolve_with_metadata(
            KEY, accept="Application/DID+JSON; charset=utf-8")
        self.assertTrue(result.ok)

    def test_a_non_string_accept_is_a_caller_error_and_raised(self):
        # Not a representation question: there is no Media Type to refuse.
        with self.assertRaises(DIDError):
            didmod.resolve_with_metadata(KEY, accept=5)
        with self.assertRaises(DIDError):
            didmod.resolve_with_metadata(KEY, accept="   ")


class RaisedRatherThanMislabelledTest(unittest.TestCase):
    def test_a_did_url_with_a_path_is_raised_not_called_invalid(self):
        # Valid syntax, wrong function: 7.2 dereferences, 7.1 resolves. No common
        # error value says that, and invalidDid would blame a well-formed DID.
        with self.assertRaises(DIDError) as caught:
            didmod.resolve_with_metadata("did:web:alice.example/files/resume")
        self.assertIn("does not dereference", str(caught.exception))

    def test_a_document_that_was_found_and_is_wrong_is_raised(self):
        # `notFound` would deny it was retrieved; `invalidDid` would blame the DID.
        for document in ({"id": "did:web:other.example"}, ["not", "an", "object"], "text"):
            with self.subTest(document=document):
                with self.assertRaises(DIDError):
                    didmod.resolve_with_metadata(WEB, fetcher=_fetcher(document))

    def test_the_detail_field_is_named_as_this_builds_own(self):
        # `uibcDetail` is not a DID Core property, and the name says whose it is.
        self.assertIn("uibcDetail",
                      didmod.resolve_with_metadata("did:example").did_resolution_metadata)
        self.assertNotIn("uibcDetail", didmod.resolve_with_metadata(KEY).did_resolution_metadata)


class ResultObjectTest(unittest.TestCase):
    def test_repr_says_whether_it_worked(self):
        self.assertIn("ok=True", repr(didmod.resolve_with_metadata(KEY)))
        self.assertIn("invalidDid", repr(didmod.resolve_with_metadata("did:example")))

    def test_resolve_still_raises_so_existing_callers_do_not_change(self):
        # resolve() keeps its contract: a document, or an exception.
        with self.assertRaises(DIDError):
            didmod.resolve("did:example")
        self.assertEqual(didmod.resolve(KEY)["id"], KEY)


if __name__ == "__main__":
    unittest.main()
