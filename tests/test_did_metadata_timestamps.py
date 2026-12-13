"""The rest of DID document metadata: three timestamps, one boolean, two version strings.

DID Core 7.1.3, verbatim:

    created: "The value of the property MUST be a string formatted as an XML Datetime
    normalized to UTC 00:00:00 and without sub-second decimal precision. For example:
    2020-12-20T19:17:47Z."

    updated: "The value of the property MUST follow the same formatting rules as the
    created property."

    deactivated: "DID document metadata MUST include this property with the boolean
    value true. If a DID has not been deactivated, this property is OPTIONAL, but if
    included, MUST have the boolean value false."

    nextUpdate: "The value of the property MUST follow the same formatting rules as the
    created property."

    versionId / nextVersionId: "The value of the property MUST be an ASCII string."

Round 89 judged the two equivalence keys and left the rest unread, so metadata saying
`created: "2026-12-13"` (no time, no zone), `deactivated: "true"` (the string),
`deactivated: 1`, `versionId: ""`, or `updated: 123` passed `document_metadata_problem`
with no complaint.
"""
import unittest

from uibc_core import did as didmod
from uibc_core.did import DIDError

WEB = "did:web:alice.example"


class TimestampTest(unittest.TestCase):
    def test_the_spec_example_is_accepted(self):
        for name in ("created", "updated", "nextUpdate"):
            with self.subTest(name=name):
                self.assertIsNone(didmod.document_metadata_problem(
                    {name: "2020-12-20T19:17:47Z"}, WEB))

    def test_a_date_without_a_time_is_refused(self):
        problem = didmod.document_metadata_problem({"created": "2026-12-13"}, WEB)
        self.assertIn("metadata property", problem)
        self.assertIn("UTC XML datetime", problem)

    def test_sub_second_precision_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.DIDResolutionResult(
                WEB, {"id": WEB},
                did_document_metadata={"updated": "2020-12-20T19:17:47.123Z"})

    def test_a_numeric_offset_is_refused(self):
        # "normalized to UTC 00:00:00" means the Z form; +00:00 is the same instant
        # and not the same string, and 7.1.3 fixes the string.
        self.assertIn("UTC XML datetime", didmod.document_metadata_problem(
            {"created": "2020-12-20T19:17:47+00:00"}, WEB))

    def test_a_date_that_does_not_exist_is_refused(self):
        self.assertIn("does not exist", didmod.document_metadata_problem(
            {"nextUpdate": "2026-13-01T00:00:00Z"}, WEB))

    def test_24_00_00_stays_legal_because_xs_datetime_allows_it(self):
        # Same decision as the `versionTime` parameter: xs:dateTime allows 24:00:00 as
        # the end of a day, so refusing it would be a false refusal.
        self.assertIsNone(didmod.document_metadata_problem(
            {"created": "2020-12-20T24:00:00Z"}, WEB))

    def test_a_non_string_timestamp_is_refused(self):
        for value in (123, None, ["2020-12-20T19:17:47Z"]):
            with self.subTest(value=value):
                self.assertIn("UTC XML datetime string",
                              didmod.document_metadata_problem({"updated": value}, WEB))


class DeactivatedTest(unittest.TestCase):
    def test_true_is_accepted(self):
        self.assertIsNone(didmod.document_metadata_problem({"deactivated": True}, WEB))

    def test_false_is_accepted(self):
        self.assertIsNone(didmod.document_metadata_problem({"deactivated": False}, WEB))

    def test_the_string_true_is_refused(self):
        problem = didmod.document_metadata_problem({"deactivated": "true"}, WEB)
        self.assertIn("boolean", problem)

    def test_one_is_refused_even_though_it_is_truthy(self):
        # Python reads 1 as True in a boolean test; 7.1.3 does not.
        self.assertIn("boolean", didmod.document_metadata_problem({"deactivated": 1}, WEB))

    def test_zero_is_refused_too(self):
        self.assertIn("boolean", didmod.document_metadata_problem({"deactivated": 0}, WEB))

    def test_none_is_refused(self):
        self.assertIn("boolean", didmod.document_metadata_problem(
            {"deactivated": None}, WEB))

    def test_absence_is_not_a_fault(self):
        self.assertIsNone(didmod.document_metadata_problem({}, WEB))


class VersionStringTest(unittest.TestCase):
    def test_a_plain_version_is_accepted(self):
        self.assertIsNone(didmod.document_metadata_problem(
            {"versionId": "1", "nextVersionId": "2"}, WEB))

    def test_an_empty_version_is_refused(self):
        self.assertIn("empty", didmod.document_metadata_problem({"versionId": ""}, WEB))

    def test_a_non_ascii_version_is_refused(self):
        self.assertIn("non-ASCII", didmod.document_metadata_problem(
            {"versionId": "版本一"}, WEB))

    def test_a_non_string_version_is_refused(self):
        self.assertIn("ASCII string", didmod.document_metadata_problem(
            {"nextVersionId": 7}, WEB))


class StillNotJudgedTest(unittest.TestCase):
    def test_a_created_after_an_updated_is_not_refused(self):
        # 7.1.3 fixes the format, not the ordering, and it is the method's clock that
        # decides what the two stamps mean. Refusing an inversion would be this
        # build's rule, not the spec's.
        self.assertIsNone(didmod.document_metadata_problem(
            {"created": "2020-12-20T19:17:47Z", "updated": "2020-12-19T19:17:47Z"}, WEB))

    def test_an_updated_equal_to_created_is_legal(self):
        # 7.1.3 allows it when the two operations are less than a second apart.
        stamp = "2020-12-20T19:17:47Z"
        self.assertIsNone(didmod.document_metadata_problem(
            {"created": stamp, "updated": stamp}, WEB))

    def test_the_whole_map_still_passes_through_the_result_class(self):
        result = didmod.DIDResolutionResult(
            WEB, {"id": WEB},
            did_document_metadata={"created": "2020-12-20T19:17:47Z",
                                   "deactivated": True, "versionId": "1"})
        self.assertEqual(result.did_document_metadata["versionId"], "1")


if __name__ == "__main__":
    unittest.main()
