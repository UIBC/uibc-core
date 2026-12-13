"""`equivalentId` and `canonicalId`: the method's own claim, and its one hard rule.

DID Core 7.1.3 (DID document metadata):

    equivalentId: "If present, the value MUST be a set where each item is a string
    that conforms to the rules in Section 3.1 DID Syntax." "Each equivalentId DID
    value MUST be produced by, and a form of, the same DID method as the id property
    value."

    canonicalId: "identical to the equivalentId property except: a) it is associated
    with a single value rather than a set".

9.14 puts the contrast in one sentence: `equivalentId` "is a much stronger form of
equivalence than alsoKnownAs because the equivalence MUST be guaranteed by the
governing DID method".

Before this round this build carried `didDocumentMetadata: {}` and read nothing: a
map claiming `equivalentId: "did:web:alice.example"` (a string where a set belongs),
or offering `did:plc:abc` as another form of a `did:web` identifier, passed.
"""
import unittest

from uibc_core import did as didmod
from uibc_core.did import DIDError

WEB = "did:web:alice.example"


class EquivalentIdTest(unittest.TestCase):
    def test_absent_is_an_empty_answer(self):
        self.assertEqual(didmod.equivalent_ids({}, WEB), ())

    def test_a_set_of_the_same_method_is_read(self):
        self.assertEqual(
            didmod.equivalent_ids({"equivalentId": ["did:web:ALICE.example"]}, WEB),
            ("did:web:ALICE.example",))

    def test_the_same_value_twice_is_refused(self):
        with self.assertRaises(DIDError) as caught:
            didmod.equivalent_ids(
                {"equivalentId": [WEB, WEB]}, WEB)
        self.assertIn("twice", str(caught.exception))

    def test_a_single_string_is_refused_because_it_is_a_set(self):
        with self.assertRaises(DIDError) as caught:
            didmod.equivalent_ids({"equivalentId": WEB}, WEB)
        self.assertIn("canonicalId", str(caught.exception))

    def test_a_map_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.equivalent_ids({"equivalentId": {WEB: True}}, WEB)

    def test_a_non_string_entry_is_refused(self):
        for item in (1, None, [WEB]):
            with self.subTest(item=item):
                with self.assertRaises(DIDError):
                    didmod.equivalent_ids({"equivalentId": [item]}, WEB)

    def test_a_string_that_is_not_a_did_is_refused(self):
        for item in ("alice.example", "did:web", "did:", "https://alice.example/"):
            with self.subTest(item=item):
                with self.assertRaises(DIDError):
                    didmod.equivalent_ids({"equivalentId": [item]}, WEB)

    def test_another_method_is_refused_and_the_message_says_why(self):
        # 7.1.3: "MUST be produced by, and a form of, the same DID method".
        with self.assertRaises(DIDError) as caught:
            didmod.equivalent_ids({"equivalentId": ["did:plc:abc123"]}, WEB)
        message = str(caught.exception)
        self.assertIn("did:plc", message)
        self.assertIn("alsoKnownAs", message)

    def test_a_non_metadata_value_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.equivalent_ids(["did:web:ALICE.example"], WEB)


class CanonicalIdTest(unittest.TestCase):
    def test_absent_is_none(self):
        self.assertIsNone(didmod.canonical_id({}, WEB))

    def test_the_single_value_form_is_the_legal_one(self):
        self.assertEqual(didmod.canonical_id({"canonicalId": WEB}, WEB), WEB)

    def test_a_set_is_refused_because_it_is_one_value(self):
        with self.assertRaises(DIDError) as caught:
            didmod.canonical_id({"canonicalId": [WEB]}, WEB)
        self.assertIn("equivalentId", str(caught.exception))

    def test_a_non_string_is_refused(self):
        for value in (1, None, {"did": WEB}):
            with self.subTest(value=value):
                with self.assertRaises(DIDError):
                    didmod.canonical_id({"canonicalId": value}, WEB)

    def test_another_method_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.canonical_id({"canonicalId": "did:key:z6Mk"}, WEB)


class MetadataMapTest(unittest.TestCase):
    def test_a_clean_map_has_no_problem(self):
        self.assertIsNone(didmod.document_metadata_problem(
            {"equivalentId": ["did:web:ALICE.example"], "canonicalId": WEB}, WEB))

    def test_an_empty_map_has_no_problem(self):
        self.assertIsNone(didmod.document_metadata_problem({}, WEB))

    def test_unknown_keys_are_not_a_fault(self):
        # 7.3 keeps the registry open; refusing a method's own extension would refuse
        # documents the spec allows.
        self.assertIsNone(didmod.document_metadata_problem(
            {"created": "2026-12-13T00:00:00Z", "uibcWhatever": {"a": 1}}, WEB))

    def test_a_non_map_is_a_fault(self):
        self.assertIn("map", didmod.document_metadata_problem([], WEB))

    def test_the_canonical_value_need_not_appear_in_the_equivalent_set(self):
        # 7.1.3 does not require it, and inventing the requirement would refuse
        # metadata that is legal as written.
        self.assertIsNone(didmod.document_metadata_problem(
            {"equivalentId": ["did:web:ALICE.example"], "canonicalId": "did:web:other.example"},
            WEB))


class WiringTest(unittest.TestCase):
    def test_a_resolution_result_carries_valid_metadata(self):
        result = didmod.DIDResolutionResult(
            WEB, {"id": WEB}, did_document_metadata={"equivalentId": ["did:web:ALICE.example"]})
        self.assertEqual(result.did_document_metadata,
                         {"equivalentId": ["did:web:ALICE.example"]})

    def test_a_resolution_result_refuses_metadata_this_build_can_judge_wrong(self):
        with self.assertRaises(DIDError):
            didmod.DIDResolutionResult(WEB, {"id": WEB},
                                       did_document_metadata={"canonicalId": "did:plc:abc"})

    def test_plain_resolution_still_returns_empty_metadata(self):
        # did:web has no registry and so defines no alternative forms; `{}` is the
        # honest answer, not an omission.
        result = didmod.resolve_with_metadata(
            WEB, fetcher=lambda url, timeout: {"id": WEB})
        self.assertEqual(result.did_document_metadata, {})

    def test_the_judged_keys_are_the_ones_7_1_3_defines(self):
        # Round 89 judged the two equivalence keys; round 90 added the timestamps,
        # `deactivated` and the two version strings. The list is the spec's 7.1.3
        # common properties, not a build-specific subset.
        self.assertEqual(didmod.JUDGED_DOCUMENT_METADATA,
                         ("created", "updated", "deactivated", "nextUpdate",
                          "versionId", "nextVersionId", "equivalentId", "canonicalId"))


if __name__ == "__main__":
    unittest.main()
