"""DID URL parameters that ask for another version: refused, not silently ignored.

DID Core 3.2.1, verbatim:

    "Adding a DID parameter to a DID URL means that the parameter becomes part of
    the identifier for a resource."

    versionId   "Identifies a specific version of a DID document to be resolved (the
                version ID could be sequential, or a UUID, or method-specific)."
    versionTime "Identifies a certain version timestamp of a DID document to be
                resolved. That is, the DID document that was valid for a DID at a
                certain time."
    hl          "A resource hash of the DID document to add integrity protection, as
                specified in [HASHLINK]."  (non-normative)

Before this round `resolve_with_metadata`, `resolve_representation` and `dereference`
each parsed these and then resolved the *current* document, reporting success. A caller
that asked for version 1 was handed whatever was current and told it was fine. The
plain `resolve()` refused the query, but with a parser message, not with a reason.

This build keeps no version history, so the honest answer is a refusal that names what
was asked for and why it cannot be delivered -- `notFound` for the two functions that
report errors as codes, a raised `DIDError` for `resolve`, which raises.
"""
import unittest

from uibc_core import did as didmod

WEB = "did:web:alice.example"
DOC = {"id": WEB,
       "verificationMethod": [{"id": "#k", "type": "Ed25519VerificationKey2020",
                               "controller": WEB, "publicKeyMultibase": "z6Mkabc"}],
       "service": [{"id": "#files", "type": "DIDComm",
                    "serviceEndpoint": "https://alice.example/files/"}]}


def _f(url, timeout):
    return DOC


class ThePlainDIDStillResolvesTest(unittest.TestCase):
    def test_no_parameter_is_no_problem(self):
        self.assertTrue(didmod.resolve_with_metadata(WEB, fetcher=_f).ok)
        self.assertTrue(didmod.resolve_representation(WEB, fetcher=_f).ok)
        self.assertTrue(didmod.dereference(WEB, fetcher=_f).ok)

    def test_service_and_relative_ref_are_not_refused_as_versions(self):
        result = didmod.dereference(
            WEB + "?service=files&relativeRef=/x", fetcher=_f,
            resource_fetcher=lambda target, timeout: (b"%PDF", "application/pdf"))
        self.assertTrue(result.ok)


class VersionIdTest(unittest.TestCase):
    def test_resolve_with_metadata_refuses_instead_of_answering_current(self):
        result = didmod.resolve_with_metadata(WEB + "?versionId=1", fetcher=_f)
        self.assertEqual(result.error, "notFound")
        self.assertIsNone(result.did_document)
        self.assertIn("versionId", result.did_resolution_metadata["uibcDetail"])

    def test_resolve_representation_refuses(self):
        result = didmod.resolve_representation(WEB + "?versionId=1", fetcher=_f)
        self.assertEqual(result.error, "notFound")
        self.assertIsNone(result.did_document_stream)

    def test_dereference_refuses(self):
        result = didmod.dereference(WEB + "?versionId=1", fetcher=_f)
        self.assertEqual(result.error, "notFound")
        self.assertIsNone(result.content_stream)

    def test_resolve_raises_with_the_reason(self):
        with self.assertRaises(didmod.DIDError) as caught:
            didmod.resolve(WEB + "?versionId=1", fetcher=_f)
        self.assertIn("version history", str(caught.exception))

    def test_the_refusal_quotes_the_spec_s_sentence(self):
        # A reader of the detail should be able to find the rule it rests on.
        result = didmod.resolve_with_metadata(WEB + "?versionId=1", fetcher=_f)
        self.assertIn("Identifies a specific version", result.did_resolution_metadata["uibcDetail"])

    def test_a_percent_encoded_version_id_is_still_a_version_request(self):
        result = didmod.resolve_with_metadata(WEB + "?versionId=v%2F1", fetcher=_f)
        self.assertEqual(result.error, "notFound")


class VersionTimeTest(unittest.TestCase):
    GOOD = "2020-12-20T19:17:47Z"

    def test_a_well_formed_version_time_is_refused_not_answered(self):
        result = didmod.resolve_with_metadata(WEB + "?versionTime=" + self.GOOD, fetcher=_f)
        self.assertEqual(result.error, "notFound")
        self.assertIn("valid", result.did_resolution_metadata["uibcDetail"])

    def test_a_malformed_version_time_is_still_invalid_syntax(self):
        # The value rule is checked at parse time (3.2.1 asks for an XSD datetime
        # normalised to UTC with no sub-second precision), so a bad one never reaches
        # the version question.
        result = didmod.resolve_with_metadata(WEB + "?versionTime=2020-12-20", fetcher=_f)
        self.assertEqual(result.error, "invalidDid")

    def test_sub_second_precision_is_invalid_syntax_too(self):
        result = didmod.resolve_with_metadata(
            WEB + "?versionTime=2020-12-20T19:17:47.5Z", fetcher=_f)
        self.assertEqual(result.error, "invalidDid")


class TwoSelectorsTest(unittest.TestCase):
    def test_version_id_and_version_time_together_are_refused(self):
        result = didmod.resolve_with_metadata(
            WEB + "?versionId=1&versionTime=2020-12-20T19:17:47Z", fetcher=_f)
        self.assertEqual(result.error, "notFound")
        detail = result.did_resolution_metadata["uibcDetail"]
        self.assertIn("no rule for combining", detail)

    def test_the_refusal_names_both_parameters(self):
        detail = didmod.dereference(
            WEB + "?versionId=1&versionTime=2020-12-20T19:17:47Z",
            fetcher=_f).dereferencing_metadata["uibcDetail"]
        self.assertIn("versionId", detail)
        self.assertIn("versionTime", detail)


class HashlinkTest(unittest.TestCase):
    def test_a_hashlink_parameter_is_refused_because_it_cannot_be_checked(self):
        result = didmod.dereference(WEB + "?hl=hl:sha-256:z2LC", fetcher=_f)
        self.assertEqual(result.error, "notFound")
        self.assertIn("HASHLINK", result.dereferencing_metadata["uibcDetail"])

    def test_a_hashlink_is_refused_in_resolution_too(self):
        self.assertEqual(
            didmod.resolve_with_metadata(WEB + "?hl=hl:sha-256:z2LC", fetcher=_f).error,
            "notFound")


class ParseTimeStaysParseTimeTest(unittest.TestCase):
    def test_an_empty_version_id_is_still_a_syntax_error(self):
        # `_check_parameter` refuses an empty value before the version question is
        # ever asked: "name=value pairs", not "name=".
        self.assertEqual(didmod.resolve_with_metadata(WEB + "?versionId=", fetcher=_f).error,
                         "invalidDid")

    def test_an_unregistered_parameter_is_not_a_version_request(self):
        # 3.2.1: "Support for all DID Parameters is OPTIONAL" and methods add their
        # own, so an unknown name is read and carried, not treated as a version.
        self.assertTrue(didmod.resolve_with_metadata(WEB + "?foo=bar", fetcher=_f).ok)

    def test_the_helper_answers_none_for_a_bare_did(self):
        self.assertIsNone(didmod.unavailable_parameter_problem(didmod.did_url(WEB)))


if __name__ == "__main__":
    unittest.main()
