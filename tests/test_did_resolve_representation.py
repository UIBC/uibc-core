"""resolveRepresentation: the byte stream 7.1 defines, and the two media types 6.3 names.

DID Core 7.1, verbatim:

    resolve(did, resolutionOptions) -> « didResolutionMetadata, didDocument,
    didDocumentMetadata »
    resolveRepresentation(did, resolutionOptions) -> « didResolutionMetadata,
    didDocumentStream, didDocumentMetadata »

    "The resolve function returns the DID document in its abstract form (a map). The
    resolveRepresentation function returns a byte stream of the DID Document formatted
    in the corresponding representation."

    "If resolveRepresentation was called, this structure MUST contain a contentType
    property containing the Media Type of the representation found in the
    didDocumentStream. If the resolution is not successful, this structure MUST contain
    an error property describing the error."

6.3.1, on the JSON-LD media type: "JSON-LD production MUST include the
representation-specific @context entry."

Before this round the build had `resolve()` only: `didResolutionMetadata` had no
`contentType` anywhere, and a caller had to serialise the map itself -- at which point
nothing in this repository decided whether the bytes were JSON or JSON-LD.
"""
import json
import unittest

from uibc_core import did as didmod

WEB = "did:web:alice.example"

DOC = {"id": WEB,
       "verificationMethod": [{"id": WEB + "#k", "type": "Ed25519VerificationKey2020",
                               "controller": WEB, "publicKeyMultibase": "z6Mkabc"}]}
DOC_LD = dict(DOC, **{"@context": "https://www.w3.org/ns/did/v1"})


def _fetcher(document):
    return lambda url, timeout: document


def _resolve(accept=None, document=None):
    kwargs = {} if accept is None else {"accept": accept}
    return didmod.resolve_representation(
        WEB, fetcher=_fetcher(DOC if document is None else document), **kwargs)


class TheTwoMediaTypesTest(unittest.TestCase):
    def test_json_is_the_default_and_says_so(self):
        result = _resolve()
        self.assertEqual(result.content_type, "application/did+json")
        self.assertEqual(result.did_resolution_metadata["contentType"],
                         "application/did+json")

    def test_the_stream_is_the_document_and_nothing_else(self):
        result = _resolve()
        self.assertEqual(json.loads(result.did_document_stream), DOC)

    def test_the_stream_carries_no_whitespace_padding(self):
        # Deterministic bytes matter: a receipt over this stream cannot depend on how
        # a caller happened to lay the map out.
        result = _resolve()
        self.assertNotIn(b", ", result.did_document_stream)
        self.assertEqual(result.did_document_stream,
                         didmod.resolve_representation(
                             WEB, fetcher=_fetcher(DOC)).did_document_stream)

    def test_non_ascii_content_survives_as_utf8(self):
        document = dict(DOC, alsoKnownAs=["did:web:b.example"])
        document["uibcNote"] = "中文"
        result = didmod.resolve_representation(WEB, fetcher=_fetcher(document))
        self.assertIn("中文".encode("utf-8"), result.did_document_stream)

    def test_a_query_string_on_the_media_type_is_ignored(self):
        for accept in ("application/did+json;q=0.9",
                       " APPLICATION/DID+JSON ; q=1 ",
                       "application/did+json;charset=utf-8"):
            with self.subTest(accept=accept):
                self.assertEqual(_resolve(accept).content_type, "application/did+json")

    def test_an_unknown_media_type_is_representation_not_supported(self):
        result = _resolve("text/html")
        self.assertEqual(result.error, "representationNotSupported")
        self.assertIsNone(result.did_document_stream)
        self.assertNotIn("contentType", result.did_resolution_metadata)

    def test_an_empty_or_non_string_accept_raises(self):
        for accept in ("", "   ", 3, ["application/did+json"]):
            with self.subTest(accept=accept):
                with self.assertRaises(didmod.DIDError):
                    didmod.resolve_representation(WEB, accept=accept,
                                                  fetcher=_fetcher(DOC))


class JsonLdIsConditionalTest(unittest.TestCase):
    def test_a_document_with_context_becomes_a_json_ld_stream(self):
        result = _resolve("application/did+ld+json", DOC_LD)
        self.assertTrue(result.ok)
        self.assertEqual(result.content_type, "application/did+ld+json")
        self.assertEqual(json.loads(result.did_document_stream)["@context"],
                         "https://www.w3.org/ns/did/v1")

    def test_a_document_without_context_is_refused_not_labelled(self):
        result = _resolve("application/did+ld+json", DOC)
        self.assertEqual(result.error, "representationNotSupported")
        self.assertIn("6.3.1", result.did_resolution_metadata["uibcDetail"])

    def test_a_context_of_the_wrong_vocabulary_is_refused(self):
        document = dict(DOC, **{"@context": ["https://example.com/other/v1"]})
        result = _resolve("application/did+ld+json", document)
        self.assertEqual(result.error, "representationNotSupported")

    def test_a_layered_context_starting_with_this_vocabulary_is_fine(self):
        document = dict(DOC, **{"@context": ["https://www.w3.org/ns/did/v1",
                                             "https://example.com/more"]})
        self.assertTrue(_resolve("application/did+ld+json", document).ok)

    def test_plain_json_does_not_require_the_context(self):
        # 6.3.1's sentence is about JSON-LD production only; the plain type is legal
        # for a document with no @context at all.
        self.assertTrue(_resolve("application/did+json", DOC).ok)


class RefusalsTest(unittest.TestCase):
    def test_a_path_in_the_did_url_raises_rather_than_coding(self):
        # Same decision as resolve_with_metadata: none of the three common error
        # values says "you called the wrong function".
        with self.assertRaises(didmod.DIDError):
            didmod.resolve_representation(WEB + "/path",
                                          fetcher=_fetcher(DOC))

    def test_a_syntactically_bad_did_is_invalid_did(self):
        result = didmod.resolve_representation("not-a-did", fetcher=_fetcher(DOC))
        self.assertEqual(result.error, "invalidDid")

    def test_an_fragment_the_document_does_not_declare_is_not_found(self):
        result = didmod.resolve_representation(WEB + "#nope", fetcher=_fetcher(DOC))
        self.assertEqual(result.error, "notFound")

    def test_a_fragment_the_document_declares_resolves(self):
        result = didmod.resolve_representation(WEB + "#k", fetcher=_fetcher(DOC))
        self.assertTrue(result.ok)

    def test_an_unsupported_method_is_not_found(self):
        result = didmod.resolve_representation("did:example:123")
        self.assertEqual(result.error, "notFound")

    def test_a_failed_fetch_is_not_found(self):
        def boom(url, timeout):
            raise OSError("connection refused")

        result = didmod.resolve_representation(WEB, fetcher=boom)
        self.assertEqual(result.error, "notFound")


class TheTripleShapeTest(unittest.TestCase):
    def test_the_stream_key_is_named_as_the_spec_names_it(self):
        self.assertIn("didDocumentStream", _resolve().as_dict())
        self.assertNotIn("didDocument", _resolve().as_dict())

    def test_an_error_result_claims_no_content_type(self):
        # There is no stream to describe, so naming a Media Type would describe bytes
        # that do not exist.
        out = didmod.resolve_representation("text/html-not", fetcher=_fetcher(DOC)).as_dict()
        self.assertIn("error", out["didResolutionMetadata"])
        self.assertNotIn("contentType", out["didResolutionMetadata"])

    def test_a_method_supplies_metadata_and_it_is_carried(self):
        result = didmod.resolve_representation(
            WEB, fetcher=_fetcher(DOC),
            did_document_metadata={"created": "2020-12-20T19:17:47Z"})
        self.assertEqual(result.did_document_metadata["created"],
                         "2020-12-20T19:17:47Z")

    def test_bad_metadata_from_a_method_is_refused_here_too(self):
        # The same refusal the resolve triple gives: a representation result is not a
        # place where a wrong timestamp becomes somebody else's problem.
        with self.assertRaises(didmod.DIDError):
            didmod.resolve_representation(
                WEB, fetcher=_fetcher(DOC),
                did_document_metadata={"created": "2026-12-13"})

    def test_metadata_the_method_hands_in_is_carried_and_checked(self):
        with self.assertRaises(didmod.DIDError):
            didmod.DIDRepresentationResult(WEB, stream=b"{}",
                                           content_type="application/did+json",
                                           did_document_metadata={"created": "2026-12-13"})


if __name__ == "__main__":
    unittest.main()
