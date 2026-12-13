"""`alsoKnownAs` is a set of URIs, and a claim -- not a proof.

DID Core 5.1.3: the property is OPTIONAL, and "If present, the value MUST be a set
where each item in the set is a URI conforming to [RFC3986]". Two things follow that
most implementations get wrong in opposite directions:

* `controller` may be "a string or a set of strings"; `alsoKnownAs` may not. A bare
  string here is not a set, so it is refused -- quietly accepting it would accept a
  document the specification does not describe.
* 5.1.3 also says "the presence of an alsoKnownAs assertion does not prove that this
  assertion is true", and 9.14 says these values "can not be trusted without
  performing verification steps outside of the governing DID method". So nothing in
  here calls two identifiers equivalent; it says what the documents claim, and
  whether the claim is mutual.

Before this round nothing in `uibc_core.did` read the property at all: a document
whose `alsoKnownAs` was a bare string, a list of non-URIs, a list containing its own
id, or a list of integers passed every check this build had.
"""
import unittest

from uibc_core import did as didmod
from uibc_core.did import DIDError

SUBJECT = "did:web:alice.example"


def _document(claim):
    return {"id": SUBJECT, "alsoKnownAs": claim}


class SetShapeTest(unittest.TestCase):
    def test_an_absent_property_is_an_empty_answer(self):
        self.assertEqual(didmod.also_known_as({"id": SUBJECT}), ())

    def test_an_empty_set_is_accepted_and_says_nothing(self):
        # 5.1.3 does not say "one or more" here (verification relationships do), so
        # refusing an empty set would be a rule this build made up.
        self.assertEqual(didmod.also_known_as(_document([])), ())

    def test_a_one_item_set_is_read(self):
        self.assertEqual(didmod.also_known_as(_document(["https://alice.example/"])),
                         ("https://alice.example/",))

    def test_the_order_is_kept(self):
        claim = ["https://one.example/", "did:web:two.example"]
        self.assertEqual(didmod.also_known_as(_document(claim)), tuple(claim))

    def test_a_bare_string_is_refused_because_this_property_is_a_set_only(self):
        with self.assertRaises(DIDError) as caught:
            didmod.also_known_as(_document("https://alice.example/"))
        message = str(caught.exception)
        self.assertIn("requires a set", message)
        self.assertIn("controller", message)

    def test_a_map_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.also_known_as(_document({"https://alice.example/": True}))

    def test_a_non_document_is_refused(self):
        for value in ([], "text", None, 4):
            with self.subTest(value=value):
                with self.assertRaises(DIDError):
                    didmod.also_known_as(value)


class UriItemTest(unittest.TestCase):
    def test_a_relative_reference_is_refused(self):
        # "alice.example" is a relative reference; RFC3986 URI carries a scheme.
        with self.assertRaises(DIDError) as caught:
            didmod.also_known_as(_document(["alice.example"]))
        self.assertIn("no scheme", str(caught.exception))

    def test_a_non_string_item_is_refused(self):
        for item in (1, None, ["https://x"], {"u": "https://x"}):
            with self.subTest(item=item):
                with self.assertRaises(DIDError):
                    didmod.also_known_as(_document([item]))

    def test_an_empty_item_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.also_known_as(_document([""]))

    def test_a_non_ascii_item_is_refused(self):
        with self.assertRaises(DIDError) as caught:
            didmod.also_known_as(_document(["https://alice.example/文件"]))
        self.assertIn("non-ASCII", str(caught.exception))

    def test_a_bad_percent_escape_is_refused(self):
        for item in ("https://alice.example/%zz", "https://alice.example/%2"):
            with self.subTest(item=item):
                with self.assertRaises(DIDError):
                    didmod.also_known_as(_document([item]))

    def test_a_percent_encoded_path_is_accepted(self):
        self.assertEqual(didmod.also_known_as(_document(["https://alice.example/caf%C3%A9"])),
                         ("https://alice.example/caf%C3%A9",))

    def test_any_rfc3986_scheme_counts_not_only_http_and_did(self):
        # 5.1.3 says URI, and 9.14 notes these may not be governed by any DID method.
        claim = ["mailto:alice@example.com", "urn:isbn:9780262510875",
                 "acct:alice@example.com", "https://alice.example/"]
        self.assertEqual(didmod.also_known_as(_document(claim)), tuple(claim))

    def test_the_scheme_is_case_insensitive(self):
        self.assertEqual(didmod.also_known_as(_document(["HTTPS://alice.example/"])),
                         ("HTTPS://alice.example/",))


class MeaningTest(unittest.TestCase):
    def test_the_documents_own_id_is_not_an_other_identifier(self):
        # "the subject of this identifier is also identified by one or more *other*
        # identifiers" -- naming itself asserts nothing.
        with self.assertRaises(DIDError) as caught:
            didmod.also_known_as(_document([SUBJECT]))
        self.assertIn("other", str(caught.exception))

    def test_a_repeated_item_is_refused(self):
        with self.assertRaises(DIDError) as caught:
            didmod.also_known_as(_document(["https://x.example/", "https://x.example/"]))
        self.assertIn("twice", str(caught.exception))


class ReciprocityTest(unittest.TestCase):
    def test_mutual_claims_are_reported_as_reciprocated(self):
        first = {"id": SUBJECT, "alsoKnownAs": ["did:web:bob.example"]}
        second = {"id": "did:web:bob.example", "alsoKnownAs": [SUBJECT]}
        answer = didmod.alias_reciprocated(first, second)
        self.assertTrue(answer["reciprocated"])
        self.assertTrue(answer["forward"] and answer["backward"])

    def test_a_one_way_claim_is_not_reciprocated(self):
        # 5.1.3: "It is best practice not to consider them equivalent in the absence
        # of this inverse relationship."
        first = {"id": SUBJECT, "alsoKnownAs": ["did:web:bob.example"]}
        second = {"id": "did:web:bob.example"}
        answer = didmod.alias_reciprocated(first, second)
        self.assertFalse(answer["reciprocated"])
        self.assertTrue(answer["forward"])
        self.assertFalse(answer["backward"])

    def test_the_answer_never_says_equivalent(self):
        first = {"id": SUBJECT, "alsoKnownAs": ["did:web:bob.example"]}
        second = {"id": "did:web:bob.example", "alsoKnownAs": [SUBJECT]}
        answer = didmod.alias_reciprocated(first, second)
        self.assertIsNone(answer["equivalent"])
        self.assertIn("does not prove", answer["note"])

    def test_both_sides_must_be_documents_with_an_id(self):
        with self.assertRaises(DIDError):
            didmod.alias_reciprocated({"id": SUBJECT}, ["did:web:bob.example"])
        with self.assertRaises(DIDError):
            didmod.alias_reciprocated({"id": SUBJECT}, {"alsoKnownAs": [SUBJECT]})

    def test_a_broken_claim_on_either_side_still_refuses(self):
        with self.assertRaises(DIDError):
            didmod.alias_reciprocated({"id": SUBJECT, "alsoKnownAs": "did:web:bob.example"},
                                      {"id": "did:web:bob.example"})


class NotUsedByResolutionTest(unittest.TestCase):
    def test_a_resolved_document_is_not_judged_on_its_claims(self):
        # Documented behaviour, not an oversight: resolution returns a document; what
        # its aliases are worth is a question for a verifier with more to go on.
        document = {"id": SUBJECT, "alsoKnownAs": ["https://elsewhere.example/"]}
        result = didmod.resolve_with_metadata(
            SUBJECT, fetcher=lambda url, timeout: dict(document))
        self.assertTrue(result.ok)
        self.assertEqual(didmod.also_known_as(result.did_document),
                         ("https://elsewhere.example/",))


if __name__ == "__main__":
    unittest.main()
