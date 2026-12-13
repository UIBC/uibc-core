"""A DID URL has four parts, and this build only knew how to throw three away.

DID Core v1.0 gives the form an ABNF and then says what the query is for:
``did-url = did path-abempty [ "?" query ] [ "#" fragment ]``, and 3.2.1:
"Adding a DID parameter to a DID URL means that the parameter becomes part of
the identifier for a resource". Before this round a path or a query was refused
whole -- so ``did:example:123?service=files&relativeRef=/resume.pdf``, the one
form that addresses something inside a service, could not be read at all -- while
``#svc/path`` slipped through as a fragment and the dead ``if ...: pass`` above
it made the fragment count look checked when it was not.

The tests below are the readings: the four parts kept apart, path and query
refused where the ABNF refuses them (a bare ``?``, ``&&``, ``%zz``, a literal
non-ASCII byte), each registered parameter held to the value rule its row in
3.2.1 states (``versionTime`` an UTC XML datetime without sub-seconds,
``relativeRef`` a relative reference), and ``?service=fils`` resolved against
the document's own services rather than trusted.
"""
import unittest

from uibc_core import did as didmod
from uibc_core.did import DIDError

DOCUMENT = {
    "id": "did:web:alice.example",
    "service": [
        {"id": "#files", "type": "FileService",
         "serviceEndpoint": "https://files.example/"},
        {"id": "#msg", "type": "MessagingService",
         "serviceEndpoint": ["https://msg.example/"]},
    ],
}


def _document():
    return {"id": DOCUMENT["id"], "service": [dict(s) for s in DOCUMENT["service"]]}


class DidUrlPartsTest(unittest.TestCase):
    def test_a_path_is_segments_and_not_part_of_the_did(self):
        parts = didmod.did_url("did:example:123/path/to/thing")
        self.assertEqual(parts.did, "did:example:123")
        self.assertEqual(parts.path, "/path/to/thing")
        self.assertEqual(parts.segments, ("path", "to", "thing"))
        self.assertIsNone(parts.fragment)

    def test_a_query_is_parameters_in_document_order(self):
        parts = didmod.did_url("did:example:123?service=files&relativeRef=/resume.pdf")
        self.assertEqual(list(parts.parameters), ["service", "relativeRef"])
        self.assertEqual(parts.parameters["relativeRef"], "/resume.pdf")
        self.assertEqual(parts.repeated, ())

    def test_all_four_parts_are_kept_apart(self):
        parts = didmod.did_url(
            "did:web:alice.example/files/resume?service=files&hl=zQm#top")
        self.assertEqual(parts.did, "did:web:alice.example")
        self.assertEqual(parts.path, "/files/resume")
        self.assertEqual(parts.segments, ("files", "resume"))
        self.assertEqual(parts.parameters, {"service": "files", "hl": "zQm"})
        self.assertEqual(parts.fragment, "top")

    def test_the_did_alone_still_parses(self):
        parts = didmod.did_url("did:example:123")
        self.assertEqual((parts.path, parts.parameters, parts.fragment), ("", {}, None))

    def test_reading_a_DidURL_again_returns_it(self):
        parts = didmod.did_url("did:example:123?service=files")
        self.assertIs(didmod.did_url(parts), parts)


class DidUrlPathRefusalTest(unittest.TestCase):
    def test_an_empty_segment_is_refused(self):
        # path-abempty is *( "/" segment ): one slash per boundary, never two.
        with self.assertRaises(DIDError) as caught:
            didmod.did_url("did:example:123//path")
        self.assertIn("empty segment", str(caught.exception))

    def test_a_bad_percent_escape_is_refused(self):
        for text in ("did:example:123/%zz", "did:example:123/%2", "did:example:123/%",
                     "did:example:123?service=fi%zzles"):
            with self.subTest(text=text):
                with self.assertRaises(DIDError):
                    didmod.did_url(text)

    def test_a_literal_non_ascii_byte_is_refused(self):
        # A URI is ASCII; the byte has to be percent-encoded, not carried.
        with self.assertRaises(DIDError) as caught:
            didmod.did_url("did:example:123/文件")
        self.assertIn("not ASCII", str(caught.exception))

    def test_a_percent_encoded_path_segment_is_accepted(self):
        parts = didmod.did_url("did:example:123/caf%C3%A9")
        self.assertEqual(parts.segments, ("caf%C3%A9",))


class DidUrlQueryRefusalTest(unittest.TestCase):
    def test_a_bare_question_mark_is_refused(self):
        with self.assertRaises(DIDError) as caught:
            didmod.did_url("did:example:123?")
        self.assertIn("is empty", str(caught.exception))

    def test_a_double_ampersand_is_refused(self):
        # An empty parameter names nothing; splitting on "&&" would make one.
        for text in ("did:example:123?service=files&&hl=z",
                     "did:example:123?service=files&"):
            with self.subTest(text=text):
                with self.assertRaises(DIDError):
                    didmod.did_url(text)

    def test_a_name_without_a_value_is_refused(self):
        with self.assertRaises(DIDError) as caught:
            didmod.did_url("did:example:123?service")
        self.assertIn("name=value", str(caught.exception))

    def test_a_repeated_name_is_reported_and_the_first_reading_kept(self):
        parts = didmod.did_url("did:example:123?service=files&service=msg")
        self.assertEqual(parts.parameters["service"], "files")
        self.assertEqual(parts.repeated, ("service",))
        self.assertEqual(didmod.did_url("did:example:123?service=files&service=msg").parameters,
                         parts.parameters)

    def test_an_unregistered_parameter_is_read_not_refused(self):
        # 3.2.1: method specifications add their own parameters; support is OPTIONAL.
        parts = didmod.did_url("did:example:123?methodSpecific=ok")
        self.assertEqual(parts.parameters["methodSpecific"], "ok")


class DidParameterValueTest(unittest.TestCase):
    def test_an_empty_service_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.did_url("did:example:123?service=")

    def test_an_absolute_uri_for_service_is_refused(self):
        # The parameter identifies a service *by id in this document*, not by address.
        with self.assertRaises(DIDError) as caught:
            didmod.did_url("did:example:123?service=https://files.example/")
        self.assertIn("absolute URI", str(caught.exception))

    def test_version_time_accepts_a_utc_xml_datetime(self):
        for text in ("2020-12-20T19:17:47Z", "2024-02-29T00:00:00Z",
                     "2020-12-20T24:00:00Z", "2016-12-31T23:59:60Z"):
            with self.subTest(text=text):
                self.assertEqual(
                    didmod.did_url("did:example:123?versionTime=" + text)
                    .parameters["versionTime"], text)

    def test_version_time_refuses_a_sub_second_value(self):
        with self.assertRaises(DIDError) as caught:
            didmod.did_url("did:example:123?versionTime=2020-12-20T19:17:47.123Z")
        self.assertIn("sub-", str(caught.exception))

    def test_version_time_refuses_a_non_utc_offset(self):
        for text in ("2020-12-20T19:17:47+00:00", "2020-12-20T19:17:47"):
            with self.subTest(text=text):
                with self.assertRaises(DIDError):
                    didmod.did_url("did:example:123?versionTime=" + text)

    def test_version_time_refuses_a_date_that_does_not_exist(self):
        for text in ("2021-02-30T00:00:00Z", "2020-13-01T00:00:00Z",
                     "2020-12-20T24:01:00Z"):
            with self.subTest(text=text):
                with self.assertRaises(DIDError):
                    didmod.did_url("did:example:123?versionTime=" + text)

    def test_relative_ref_refuses_a_scheme(self):
        for text in ("https://files.example/x", "did:example:123#k", "/a%zz"):
            with self.subTest(text=text):
                with self.assertRaises(DIDError):
                    didmod.did_url("did:example:123?service=files&relativeRef=" + text)

    def test_relative_ref_refuses_a_network_path(self):
        with self.assertRaises(DIDError) as caught:
            didmod.did_url("did:example:123?service=files&relativeRef=//evil.example/x")
        self.assertIn("network-path", str(caught.exception))

    def test_relative_ref_refuses_an_empty_value(self):
        with self.assertRaises(DIDError):
            didmod.did_url("did:example:123?service=files&relativeRef=")


class ServiceForUrlTest(unittest.TestCase):
    def test_a_bare_name_selects_the_service_with_that_fragment(self):
        service = didmod.service_for_url(_document(), "did:web:alice.example?service=files")
        self.assertEqual(service["type"], ["FileService"])
        self.assertEqual(service["serviceEndpoint"], ["https://files.example/"])

    def test_a_hash_prefixed_name_selects_the_same_service(self):
        self.assertEqual(
            didmod.service_for_url(_document(), "did:web:alice.example?service=%23files"),
            didmod.service_for_url(_document(), "did:web:alice.example?service=files"))

    def test_an_absolute_id_selects_the_same_service(self):
        self.assertEqual(
            didmod.service_for_url(_document(),
                            "did:web:alice.example?service=did:web:alice.example%23msg"),
            {"id": "did:web:alice.example#msg", "type": ["MessagingService"],
             "serviceEndpoint": ["https://msg.example/"]})

    def test_a_name_this_document_does_not_have_is_refused(self):
        with self.assertRaises(DIDError) as caught:
            didmod.service_for_url(_document(), "did:web:alice.example?service=fils")
        message = str(caught.exception)
        self.assertIn("fils", message)
        self.assertIn("did:web:alice.example#files", message)

    def test_a_relative_ref_without_a_service_is_refused(self):
        with self.assertRaises(DIDError) as caught:
            didmod.service_for_url(_document(),
                            "did:web:alice.example?relativeRef=/resume.pdf")
        self.assertIn("no service", str(caught.exception))

    def test_no_service_parameter_at_all_is_refused(self):
        with self.assertRaises(DIDError):
            didmod.service_for_url(_document(), "did:web:alice.example#files")

    def test_the_splitter_no_longer_silently_drops_a_path(self):
        # split_did_url returns two values; keeping the contract means refusing
        # the parts it cannot return, and saying where to read them instead.
        with self.assertRaises(DIDError) as caught:
            didmod.split_did_url("did:web:alice.example/files")
        self.assertIn("did_url()", str(caught.exception))
        self.assertEqual(didmod.split_did_url("did:web:alice.example#files"),
                         ("did:web:alice.example", "files"))


class DidUrlEqualityTest(unittest.TestCase):
    def test_two_readings_of_one_url_are_equal(self):
        first = didmod.did_url("did:example:123/a?service=files#f")
        second = didmod.did_url("did:example:123/a?service=files#f")
        self.assertEqual(first, second)
        self.assertEqual(hash(first), hash(second))
        self.assertEqual(len({first, second}), 1)
        self.assertNotEqual(first, didmod.did_url("did:example:123/b?service=files#f"))

    def test_repr_names_the_parts(self):
        self.assertIn("parameters", repr(didmod.DidURL("did:example:1", "", (), {}, (), None)))


if __name__ == "__main__":
    unittest.main()
