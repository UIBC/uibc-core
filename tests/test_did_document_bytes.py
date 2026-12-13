"""The bytes a host sends were never checked -- only the JSON they happened to parse into.

`_fetch_json` threw the response header away and kept the body. So a host answering
`200 text/html` -- a soft 404, a login wall, a rewritten page -- arrived at
`json.loads` and came back as "document is not JSON", which names the wrong fault:
the JSON was fine, the host had sent a web page. Size and syntax were checked;
nothing checked what the host claimed to be sending, and "not JSON" covered three
different faults with one sentence.

`_parse_document(body, content_type, url)` now checks four things in order and says
which one failed. DID Core 6.2.1 requires a producer to use `application/did+json`;
E.2 defines the JSON-LD serialisation; `application/json` is what hosts in the wild
actually send, and refusing it would refuse documents that are perfectly readable.
"""
import unittest

from uibc_core import did as didmod

URL = "https://alice.example/.well-known/did.json"
GOOD = b'{"id": "did:web:alice.example"}'

#: The same document with the entry 6.3.1 makes mandatory for the JSON-LD
#: representation. Round 88 turned that from an unchecked entry into a checked one,
#: so the media-type test below uses a document that can legally be served as LD;
#: the refusal itself is `tests/test_did_jsonld_context.py`'s business.
GOOD_LD = b'{"@context": ["https://www.w3.org/ns/did/v1"], "id": "did:web:alice.example"}'


class ContentTypeTest(unittest.TestCase):
    def test_a_did_json_document_is_accepted(self):
        self.assertEqual(didmod._parse_document(GOOD, "application/did+json", URL),
                         {"id": "did:web:alice.example"})

    def test_the_json_ld_serialisation_is_accepted(self):
        # A document that can be the JSON-LD representation: 6.3.1 wants the
        # @context entry, and since round 88 an LD response without it is refused.
        self.assertEqual(
            didmod._parse_document(GOOD_LD, "application/did+ld+json", URL)["id"],
            "did:web:alice.example")

    def test_the_json_ld_media_type_no_longer_accepts_any_json_at_all(self):
        # The line this round moved: these same bytes are fine as JSON and not fine
        # as JSON-LD.
        with self.assertRaises(didmod.DIDError):
            didmod._parse_document(GOOD, "application/did+ld+json", URL)
        self.assertEqual(didmod._parse_document(GOOD, "application/did+json", URL),
                         {"id": "did:web:alice.example"})

    def test_plain_json_is_accepted_because_hosts_send_it(self):
        self.assertEqual(didmod._parse_document(GOOD, "application/json", URL)["id"],
                         "did:web:alice.example")

    def test_parameters_and_case_do_not_change_the_media_type(self):
        for header in ("Application/JSON; charset=utf-8", " application/did+json ",
                       "application/json;charset=UTF-8"):
            with self.subTest(header=header):
                self.assertEqual(didmod._parse_document(GOOD, header, URL)["id"],
                                 "did:web:alice.example")

    def test_a_web_page_is_refused_by_its_content_type(self):
        # The soft 404: 200, and an HTML body. This is the case that used to be
        # reported as "not JSON".
        with self.assertRaises(didmod.DIDError) as caught:
            didmod._parse_document(b"<!DOCTYPE html><html></html>", "text/html; charset=utf-8",
                                   URL)
        message = str(caught.exception)
        self.assertIn("text/html", message)
        self.assertIn("not a DID document media type", message)
        self.assertNotIn("is not JSON", message)

    def test_other_media_types_are_refused(self):
        for header in ("text/plain", "application/ld+json", "application/xml",
                       "application/octet-stream"):
            with self.subTest(header=header):
                with self.assertRaises(didmod.DIDError):
                    didmod._parse_document(GOOD, header, URL)

    def test_a_missing_content_type_is_refused(self):
        for header in (None, "", "   "):
            with self.subTest(header=header):
                with self.assertRaises(didmod.DIDError) as caught:
                    didmod._parse_document(GOOD, header, URL)
                self.assertIn("no Content-Type", str(caught.exception))

    def test_the_helper_reports_without_raising(self):
        self.assertIsNone(didmod.document_content_type_problem("application/did+json"))
        self.assertIn("text/html",
                      didmod.document_content_type_problem("text/html; charset=utf-8"))


class BodyTest(unittest.TestCase):
    def test_a_body_over_the_cap_is_refused_before_it_is_read(self):
        with self.assertRaises(didmod.DIDError) as caught:
            didmod._parse_document(b"{" * (didmod.MAX_DOCUMENT_BYTES + 1),
                                   "application/json", URL)
        self.assertIn("cap", str(caught.exception))

    def test_a_body_that_is_not_bytes_is_refused(self):
        with self.assertRaises(didmod.DIDError):
            didmod._parse_document('{"id": "did:web:alice.example"}', "application/json", URL)

    def test_invalid_utf8_names_the_byte(self):
        with self.assertRaises(didmod.DIDError) as caught:
            didmod._parse_document(b'{"id": "\xff"}', "application/json", URL)
        self.assertIn("UTF-8", str(caught.exception))
        self.assertIn("byte", str(caught.exception))

    def test_broken_json_names_the_line_and_column(self):
        with self.assertRaises(didmod.DIDError) as caught:
            didmod._parse_document(b'{\n  "id": \n}', "application/json", URL)
        message = str(caught.exception)
        self.assertIn("is not JSON", message)
        self.assertIn("line", message)
        self.assertIn("column", message)

    def test_a_json_value_that_is_not_an_object_is_refused(self):
        # DID Core 6.1: "All entries of a DID document MUST be included in the root
        # JSON Object." A list is JSON, and not a document.
        for body in (b"[]", b'"did:web:alice.example"', b"42", b"null"):
            with self.subTest(body=body):
                with self.assertRaises(didmod.DIDError) as caught:
                    didmod._parse_document(body, "application/json", URL)
                self.assertIn("root JSON Object", str(caught.exception))

    def test_the_four_faults_get_four_different_messages(self):
        faults = {
            "content type": (GOOD, "text/html"),
            "size": (b"{" * (didmod.MAX_DOCUMENT_BYTES + 1), "application/json"),
            "utf-8": (b'{"id": "\xff"}', "application/json"),
            "json": (b"{", "application/json"),
        }
        messages = {}
        for name, (body, header) in faults.items():
            with self.subTest(name=name):
                with self.assertRaises(didmod.DIDError) as caught:
                    didmod._parse_document(body, header, URL)
                messages[name] = str(caught.exception)
        self.assertNotEqual(messages["content type"], messages["size"])
        self.assertNotEqual(messages["utf-8"], messages["json"])

    def test_every_message_names_the_url(self):
        with self.assertRaises(didmod.DIDError) as caught:
            didmod._parse_document(b"{", "application/json", URL)
        self.assertIn(URL, str(caught.exception))


class MediaTypeListTest(unittest.TestCase):
    def test_the_allowed_list_is_the_three_json_serialisations(self):
        self.assertEqual(didmod.DOCUMENT_CONTENT_TYPES,
                         ("application/did+json", "application/did+ld+json",
                          "application/json"))


if __name__ == "__main__":
    unittest.main()
