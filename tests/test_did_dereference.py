"""DID URL dereferencing: 7.2's third function, which this build did not have.

Verbatim, DID Core 7.2:

    dereference(didUrl, dereferenceOptions) -> « dereferencingMetadata,
                                                contentStream, contentMetadata »

    "If the dereferencing is unsuccessful, this value MUST be empty" (contentStream)
    "If the dereferencing is unsuccessful, this output MUST be an empty metadata
    structure" (contentMetadata)
    "If the dereferencing is not successful, this structure MUST contain an error
    property describing the error."

7.2.2 defines two common error values: `invalidDidUrl` and `notFound`.

Until this round `resolve()` raised on any DID URL carrying a path, and nothing
anywhere took a DID URL with a fragment or a `service` parameter to the resource it
names.
"""
import json
import unittest

from uibc_core import did as didmod

WEB = "did:web:alice.example"

DOC = {
    "id": WEB,
    "verificationMethod": [
        {"id": "#key-1", "type": "Ed25519VerificationKey2020",
         "controller": WEB, "publicKeyMultibase": "z6Mkabc"},
        {"id": WEB + "#key-2", "type": "Ed25519VerificationKey2020",
         "controller": WEB, "publicKeyMultibase": "z6Mkdef"},
    ],
    "service": [
        {"id": "#files", "type": "DIDComm",
         "serviceEndpoint": "https://alice.example/files/"},
        {"id": WEB + "#two", "type": "DIDComm",
         "serviceEndpoint": ["https://alice.example/a", "https://alice.example/b"]},
    ],
}
DOC_LD = dict(DOC, **{"@context": "https://www.w3.org/ns/did/v1"})


def _fetcher(document=DOC):
    return lambda url, timeout: document


def _deref(url, accept=None, document=DOC, **kwargs):
    if accept is not None:
        kwargs["accept"] = accept
    return didmod.dereference(url, fetcher=_fetcher(document), **kwargs)


class TheDocumentItselfTest(unittest.TestCase):
    def test_a_bare_did_dereferences_to_the_document(self):
        result = _deref(WEB)
        self.assertTrue(result.ok)
        self.assertEqual(json.loads(result.content_stream), DOC)

    def test_the_document_comes_back_with_the_media_type_it_was_asked_for(self):
        self.assertEqual(_deref(WEB).content_type, "application/did+json")
        self.assertEqual(_deref(WEB).dereferencing_metadata["contentType"],
                         "application/did+json")

    def test_json_ld_needs_the_context_like_any_json_ld_production(self):
        result = _deref(WEB, accept="application/did+ld+json", document=DOC_LD)
        self.assertEqual(result.content_type, "application/did+ld+json")

    def test_json_ld_without_context_raises_rather_than_borrowing_a_code(self):
        # 7.2.2 has no code for "that Media Type is not available here"; borrowing
        # 7.1.2's representationNotSupported would put a resolution code in a
        # dereferencing result, which is a different registry entry.
        with self.assertRaises(didmod.DIDError):
            _deref(WEB, accept="application/did+ld+json", document=DOC)

    def test_an_unknown_media_type_raises(self):
        with self.assertRaises(didmod.DIDError):
            _deref(WEB, accept="text/html")


class AFragmentIntoTheDocumentTest(unittest.TestCase):
    def test_a_relative_verification_method_id_resolves(self):
        result = _deref(WEB + "#key-1")
        self.assertTrue(result.ok)
        entry = json.loads(result.content_stream)
        self.assertEqual(entry["id"], WEB + "#key-1")
        self.assertEqual(entry["publicKeyMultibase"], "z6Mkabc")

    def test_an_absolute_verification_method_id_resolves(self):
        entry = json.loads(_deref(WEB + "#key-2").content_stream)
        self.assertEqual(entry["id"], WEB + "#key-2")

    def test_a_service_in_the_document_resolves(self):
        entry = json.loads(_deref(WEB + "#files").content_stream)
        self.assertEqual(entry["id"], WEB + "#files")
        self.assertEqual(entry["serviceEndpoint"], "https://alice.example/files/")

    def test_an_entry_that_is_neither_method_nor_service_is_not_found(self):
        result = _deref(WEB + "#nothing")
        self.assertEqual(result.error, "notFound")
        self.assertIsNone(result.content_stream)
        self.assertEqual(result.content_metadata, {})

    def test_a_bare_entry_carries_no_media_type_because_none_is_registered(self):
        # DID Core 6.3 names Media Types for DID documents. A verification method is
        # not one, so 7.2.2's SHOULD is left unmet on purpose rather than met with a
        # type this build made up.
        self.assertNotIn("contentType", _deref(WEB + "#key-1").dereferencing_metadata)

    def test_the_entry_is_the_entry_as_authored(self):
        # Nothing is added or dropped: the same keys stay, only `id` is absolute.
        original = DOC["verificationMethod"][0]
        entry = json.loads(_deref(WEB + "#key-1").content_stream)
        self.assertEqual(set(entry), set(original) | {"id"})
        self.assertEqual(entry["type"], original["type"])


class APathTest(unittest.TestCase):
    def test_a_path_alone_is_not_a_resource_this_build_can_dereference(self):
        result = _deref(WEB + "/resume.pdf")
        self.assertEqual(result.error, "notFound")
        self.assertIn("3.2 Path", result.dereferencing_metadata["uibcDetail"])

    def test_a_path_with_a_query_is_still_not_found(self):
        self.assertEqual(_deref(WEB + "/x?versionId=1").error, "notFound")


class AServiceParameterTest(unittest.TestCase):
    def test_the_service_selects_an_endpoint_and_the_bytes_come_back(self):
        seen = []

        def resource(target, timeout):
            seen.append(target)
            return b"%PDF-1.7", "application/pdf"

        result = _deref(WEB + "?service=files&relativeRef=/resume.pdf",
                        resource_fetcher=resource)
        self.assertTrue(result.ok)
        self.assertEqual(result.content_type, "application/pdf")
        # RFC 3986: a relative reference that begins with "/" replaces the whole
        # path of the base, so "files/" is dropped -- urljoin, not concatenation.
        self.assertEqual(seen, ["https://alice.example/resume.pdf"])

    def test_the_reference_resolves_against_the_endpoint_not_by_string_concatenation(self):
        seen = []

        def resource(target, timeout):
            seen.append(target)
            return b"ok", "text/plain"

        # "files/" then ".." then "other/x": the trailing slash and the ".." both
        # count, which is exactly what concatenation would get wrong.
        _deref(WEB + "?service=files&relativeRef=../other/x", resource_fetcher=resource)
        self.assertEqual(seen, ["https://alice.example/other/x"])

    def test_a_fragment_travels_with_the_external_resource(self):
        seen = []

        def resource(target, timeout):
            seen.append(target)
            return b"{}", "application/json"

        _deref(WEB + "?service=files&relativeRef=/cred#degree", resource_fetcher=resource)
        self.assertEqual(seen, ["https://alice.example/cred#degree"])

    def test_without_a_reference_the_endpoint_itself_is_the_target(self):
        seen = []

        def resource(target, timeout):
            seen.append(target)
            return b"{}", "application/json"

        _deref(WEB + "?service=files", resource_fetcher=resource)
        self.assertEqual(seen, ["https://alice.example/files/"])

    def test_no_fetcher_wired_is_not_found_and_says_why(self):
        result = _deref(WEB + "?service=files&relativeRef=/resume.pdf")
        self.assertEqual(result.error, "notFound")
        self.assertIn("no resource fetcher", result.dereferencing_metadata["uibcDetail"])

    def test_a_service_with_two_endpoints_names_no_single_address(self):
        result = _deref(WEB + "?service=two&relativeRef=/x",
                        resource_fetcher=lambda t, to: (b"", "text/plain"))
        self.assertEqual(result.error, "notFound")
        self.assertIn("2 endpoints", result.dereferencing_metadata["uibcDetail"])

    def test_a_service_parameter_naming_nothing_is_not_found(self):
        result = _deref(WEB + "?service=ghost")
        self.assertEqual(result.error, "notFound")

    def test_a_reference_without_a_service_names_nothing(self):
        self.assertEqual(_deref(WEB + "?relativeRef=/x").error, "notFound")

    def test_text_from_a_fetcher_is_encoded_rather_than_passed_as_str(self):
        result = _deref(WEB + "?service=files&relativeRef=/x",
                        resource_fetcher=lambda t, to: ("hello", "text/plain"))
        self.assertEqual(result.content_stream, b"hello")


class RefusalsTest(unittest.TestCase):
    def test_bad_syntax_is_invalid_did_url_not_invalid_did(self):
        # 7.2.2's own code for this, and the only one it has for syntax.
        result = didmod.dereference("not-a-did", fetcher=_fetcher())
        self.assertEqual(result.error, "invalidDidUrl")
        self.assertNotIn("invalidDid", result.dereferencing_metadata.values())

    def test_an_empty_fragment_is_invalid_did_url(self):
        self.assertEqual(_deref(WEB + "#").error, "invalidDidUrl")

    def test_a_failed_resolution_is_not_found(self):
        def boom(url, timeout):
            raise OSError("connection refused")

        result = didmod.dereference(WEB, fetcher=boom)
        self.assertEqual(result.error, "notFound")
        self.assertEqual(result.content_metadata, {})

    def test_an_unsupported_method_is_not_found(self):
        self.assertEqual(didmod.dereference("did:example:123").error, "notFound")

    def test_a_non_string_url_is_invalid_did_url(self):
        # A DID URL that is not a string does not conform to the ABNF either, so it
        # is the same code as any other syntax failure.
        self.assertEqual(didmod.dereference(3).error, "invalidDidUrl")


class TheTripleShapeTest(unittest.TestCase):
    def test_the_keys_are_the_names_7_2_uses(self):
        out = _deref(WEB).as_dict()
        self.assertEqual(set(out), {"dereferencingMetadata", "contentMetadata",
                                    "contentStream"})

    def test_a_failure_carries_no_stream_key_at_all(self):
        out = _deref(WEB + "#nothing").as_dict()
        self.assertNotIn("contentStream", out)
        self.assertEqual(out["contentMetadata"], {})
        self.assertIn("error", out["dereferencingMetadata"])


if __name__ == "__main__":
    unittest.main()
