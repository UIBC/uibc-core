"""`@context` under `application/did+ld+json`: a rule this build used to skip.

DID Core 6.3.1 (JSON-LD production) is short and sharp:

    JSON-LD production MUST include the representation-specific @context entry. The
    serialized value of @context MUST be the JSON String https://www.w3.org/ns/did/v1,
    or a JSON Array where the first item is the JSON String
    https://www.w3.org/ns/did/v1.

`DOCUMENT_CONTENT_TYPES` already accepted `application/did+ld+json` -- a did:web host
is free to answer with it -- and nothing looked at the entry afterwards, so a
document with no `@context` at all, or with a layered array whose first item was some
other vocabulary, parsed cleanly.

Two deliberate non-rules, both measured before they were written down: a *single*
string is legal here (Examples 22 and 24 use one), unlike `alsoKnownAs`, and the
same bytes served as `application/did+json` need no `@context` at all -- requiring it
there would refuse plain JSON documents the specification accepts.
"""
import json
import unittest

from uibc_core import did as didmod
from uibc_core.did import DIDError

V1 = "https://www.w3.org/ns/did/v1"


def _body(**extra):
    document = {"id": "did:web:alice.example"}
    document.update(extra)
    return json.dumps(document).encode("utf-8")


class ContextShapeTest(unittest.TestCase):
    def test_the_single_string_form_is_legal_here(self):
        # Examples 22 and 24 in the spec use exactly this shape; alsoKnownAs's
        # set-only rule does not carry over.
        self.assertIsNone(didmod.jsonld_context_problem({"@context": V1}))

    def test_a_layered_array_starting_with_the_w3c_context_is_legal(self):
        self.assertIsNone(didmod.jsonld_context_problem(
            {"@context": [V1, "https://did-method-extension.example/v1"]}))

    def test_a_missing_entry_is_a_fault(self):
        self.assertIn("no @context",
                      didmod.jsonld_context_problem({"id": "did:web:alice.example"}))

    def test_an_array_whose_first_item_is_another_vocabulary_is_a_fault(self):
        problem = didmod.jsonld_context_problem(
            {"@context": ["https://example.org/other/v1", V1]})
        self.assertIn("first item", problem)
        self.assertIn("layered context", problem)

    def test_an_empty_array_is_a_fault(self):
        self.assertIn("empty array", didmod.jsonld_context_problem({"@context": []}))

    def test_a_wrong_single_string_is_a_fault(self):
        self.assertIn("single string", didmod.jsonld_context_problem(
            {"@context": "https://example.org/other/v1"}))

    def test_a_map_is_a_fault(self):
        self.assertIn("JSON String or a JSON Array",
                      didmod.jsonld_context_problem({"@context": {"a": V1}}))

    def test_a_null_is_a_fault(self):
        self.assertIn("NoneType", didmod.jsonld_context_problem({"@context": None}))

    def test_a_non_document_is_a_fault(self):
        self.assertIn("not a JSON object", didmod.jsonld_context_problem([V1]))

    def test_a_number_first_item_is_a_fault(self):
        self.assertIn("first item", didmod.jsonld_context_problem({"@context": [1, V1]}))

    def test_later_items_are_not_restricted_here(self):
        # 6.3.1 restricts the first item only; inventing a rule for the rest would
        # refuse layered contexts the spec shows as valid.
        self.assertIsNone(didmod.jsonld_context_problem({"@context": [V1, {"b": 1}]}))


class ParseTest(unittest.TestCase):
    def test_the_ld_media_type_without_a_context_is_refused(self):
        with self.assertRaises(DIDError) as caught:
            didmod._parse_document(_body(), "application/did+ld+json", "u")
        self.assertIn("6.3.1", str(caught.exception))

    def test_the_ld_media_type_with_a_wrong_first_item_is_refused(self):
        with self.assertRaises(DIDError):
            didmod._parse_document(
                _body(**{"@context": ["https://example.org/other", V1]}),
                "application/did+ld+json; charset=utf-8", "u")

    def test_the_ld_media_type_with_a_good_context_passes(self):
        document = didmod._parse_document(_body(**{"@context": [V1, "https://x/v1"]}),
                                          "application/did+ld+json", "u")
        self.assertEqual(document["id"], "did:web:alice.example")

    def test_the_plain_json_media_type_still_needs_no_context(self):
        # The same bytes are a JSON representation here; 6.2 does not ask for the
        # entry, so this must stay accepted.
        for content_type in ("application/did+json", "application/json"):
            with self.subTest(content_type=content_type):
                document = didmod._parse_document(_body(), content_type, "u")
                self.assertNotIn("@context", document)

    def test_the_plain_json_media_type_is_not_judged_on_a_bad_context(self):
        document = didmod._parse_document(
            _body(**{"@context": ["https://example.org/other", V1]}), "application/json", "u")
        self.assertIn("@context", document)

    def test_a_non_json_body_is_still_reported_as_not_json_first(self):
        with self.assertRaises(DIDError) as caught:
            didmod._parse_document(b"<html>", "application/did+ld+json", "u")
        self.assertIn("is not JSON", str(caught.exception))


class ProbeFieldTest(unittest.TestCase):
    def test_the_probe_reports_a_context_problem(self):
        self.assertIn("no @context", didmod._context_problem_of_bytes(
            _body(), "application/did+ld+json"))

    def test_the_probe_reports_none_for_a_good_context(self):
        self.assertIsNone(didmod._context_problem_of_bytes(
            _body(**{"@context": V1}), "application/did+ld+json"))

    def test_the_probe_says_nothing_for_plain_json(self):
        # `None` here means "not asked", which is why the field is only filled for
        # the media type that asks.
        self.assertIsNone(didmod._context_problem_of_bytes(
            _body(), "application/did+json"))

    def test_the_probe_does_not_raise_on_bytes_that_are_not_json(self):
        self.assertIsNone(didmod._context_problem_of_bytes(b"<html>",
                                                           "application/did+ld+json"))


class RepresentationStillNotReturnedTest(unittest.TestCase):
    def test_ld_is_not_a_representation_this_build_returns(self):
        # 6.3.2 asks consumers to drop terms the @context does not define; that needs
        # a JSON-LD processor. So the rule is enforced on what arrives, not claimed
        # on what goes out.
        self.assertNotIn("application/did+ld+json", didmod.RESOLVE_REPRESENTATIONS)


if __name__ == "__main__":
    unittest.main()
