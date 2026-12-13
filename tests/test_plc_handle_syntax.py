"""did:plc's handle field, judged against the published handle syntax.

Until this round the repository checked one thing about a handle: that it did not carry
a scheme. Everything else -- at least two segments, no leading hyphen, no trailing
period, a top-level segment that cannot start with a digit, 253 characters overall, 63
per segment, ASCII only -- went unread, even though the handle is the field every reader
shows to a human.

Quotes below are from <https://atproto.com/specs/handle>, fetched 2026-12-13.
"""
import unittest

from uibc_core import did_plc as plc

from tests.test_plc_authority import _key, _op, _sign


class TestTheSyntaxTable(unittest.TestCase):
    def judge(self, handle):
        return plc.handle_syntax(handle)

    def test_a_real_handle_passes(self):
        for handle in ("atprotocol.bsky.social", "jay.bsky.app", "a.b",
                       "alice.example-test.org"):
            self.assertTrue(self.judge(handle)["ok"], handle)

    def test_a_bare_top_level_domain_is_not_a_handle(self):
        """"there must be at least two segments. That is, 'bare' top-level domains are
        not allowed as handles."""
        verdict = self.judge("bsky")
        self.assertFalse(verdict["ok"])
        self.assertIn("at least two segments", " ".join(verdict["problems"]))

    def test_a_trailing_period_is_refused(self):
        """"No proceeding or trailing ASCII periods are allowed" and "Trailing dot
        syntax for DNS names is not allowed for handles."""
        verdict = self.judge("alice.bsky.social.")
        self.assertFalse(verdict["ok"])
        self.assertIn("leading or trailing period", " ".join(verdict["problems"]))

    def test_an_empty_segment_is_refused(self):
        verdict = self.judge("alice..bsky.social")
        self.assertFalse(verdict["ok"])
        self.assertIn("a segment is empty", " ".join(verdict["problems"]))

    def test_a_hyphen_at_either_edge_of_a_segment_is_refused(self):
        """"Segments can not start or end with a hyphen."""
        for handle in ("-alice.bsky.social", "alice-.bsky.social", "alice.-bsky.social"):
            verdict = self.judge(handle)
            self.assertFalse(verdict["ok"], handle)
            self.assertIn("starts or ends with a hyphen", " ".join(verdict["problems"]))

    def test_a_top_level_segment_that_starts_with_a_digit_is_refused(self):
        """"The last segment (the 'top level domain') can not start with a numeric
        digit ... IPv4 addresses have a final segment starting with a digit."""
        verdict = self.judge("192.168.0.1")
        self.assertFalse(verdict["ok"])
        self.assertIn("starts with a digit", " ".join(verdict["problems"]))

    def test_a_port_is_not_a_handle(self):
        verdict = self.judge("alice.bsky.social:443")
        self.assertFalse(verdict["ok"])
        self.assertIn("colon", " ".join(verdict["problems"]))

    def test_a_colon_means_an_address_or_a_port_not_a_handle(self):
        """"IPv6 addresses are separated by colons"."""
        verdict = self.judge("2001:db8::1")
        self.assertFalse(verdict["ok"])
        self.assertIn("colon", " ".join(verdict["problems"]))

    def test_over_253_characters_is_refused(self):
        verdict = self.judge("a." * 127 + "bsky.social")
        self.assertFalse(verdict["ok"])
        self.assertIn("253", " ".join(verdict["problems"]))

    def test_a_segment_over_63_characters_is_refused(self):
        verdict = self.judge("x" * 64 + ".bsky.social")
        self.assertFalse(verdict["ok"])
        self.assertIn("63", " ".join(verdict["problems"]))

    def test_non_ascii_is_refused(self):
        """"The overall handle must contain only ASCII characters."""
        verdict = self.judge("alice.bäsk.social")
        self.assertFalse(verdict["ok"])
        self.assertIn("ASCII", " ".join(verdict["problems"]))

    def test_upper_case_passes_and_is_normalized(self):
        """"Handles are not case-sensitive, and should be normalized to lowercase."""
        verdict = self.judge("Alice.Bsky.Social")
        self.assertTrue(verdict["ok"])
        self.assertEqual(verdict["normalized"], "alice.bsky.social")

    def test_an_empty_or_non_string_handle_is_refused(self):
        self.assertFalse(self.judge("")["ok"])
        self.assertFalse(self.judge(None)["ok"])
        self.assertFalse(self.judge(17)["ok"])


class TestTheReservedTopLevelDomainIsNotASyntaxFailure(unittest.TestCase):
    """The specification is explicit that "Reserved top-level domains should not fail
    syntax validation (eg, in atproto Lexicon validation), but they must immediately
    fail any attempt at registration, resolution". So the two verdicts are kept apart."""

    def test_a_reserved_tld_passes_syntax(self):
        self.assertTrue(plc.handle_syntax("alice.test")["ok"])

    def test_a_reserved_tld_gets_a_registration_note(self):
        note = plc.handle_registration_note("alice.test")
        self.assertIn("reserved top-level domain", note)
        self.assertIn("registration and resolution are not", note)

    def test_a_real_tld_gets_no_note(self):
        self.assertIsNone(plc.handle_registration_note("alice.bsky.social"))


class TestTheWiringIntoOperations(unittest.TestCase):
    def setUp(self):
        self.key, self.private = _key()

    def _verdict(self, operation):
        return plc.verify_operation(plc.identifier_from_operation(operation),
                                    operation, genesis=True)

    def test_an_alias_without_a_handle_is_refused_and_names_the_reason(self):
        genesis = _sign(_op([self.key], also=["at://noseparator"]), self.private)
        with self.assertRaises(plc.PlcError) as caught:
            plc._check_data_fields(genesis, 0)
        self.assertIn("at least two segments", str(caught.exception))

    def test_an_alias_with_a_trailing_period_is_refused(self):
        genesis = _sign(_op([self.key], also=["at://alice.bsky.social."]), self.private)
        with self.assertRaises(plc.PlcError):
            plc._check_data_fields(genesis, 0)

    def test_an_alias_on_a_reserved_tld_is_an_advisory_not_a_refusal(self):
        genesis = _sign(_op([self.key], also=["at://alice.test"]), self.private)
        verdict = self._verdict(genesis)
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertEqual(len(verdict["advisories"]), 1)
        self.assertIn("reserved top-level domain", verdict["advisories"][0])

    def test_a_repeated_alias_is_reported_as_pointless(self):
        """"priority-ordered list of URIs": a repeat adds no second name."""
        genesis = _sign(_op([self.key], also=["at://alice.bsky.social",
                                              "at://alice.bsky.social"]), self.private)
        notes = plc._check_data_fields(genesis, 0)
        self.assertEqual(len(notes), 1)
        self.assertIn("lists", notes[0])
        self.assertIn("twice", notes[0])

    def test_a_legacy_handle_that_is_not_a_handle_is_refused(self):
        genesis = _sign({"type": "create", "signingKey": "did:key:zQ3shunBKsXixLxKtC5qeSG9E4J5RkGN57im31pcTzbNQnm5w",
                         "recoveryKey": "did:key:zQ3shunBKsXixLxKtC5qeSG9E4J5RkGN57im31pcTzbNQnm5w",
                         "handle": "bsky", "service": "https://bsky.social",
                         "prev": None}, self.private)
        with self.assertRaises(plc.PlcError) as caught:
            plc._check_data_fields(genesis, 0)
        self.assertIn("is not a handle", str(caught.exception))

    def test_a_legacy_handle_on_a_reserved_tld_gets_a_note(self):
        genesis = _sign({"type": "create", "signingKey": "did:key:zQ3shunBKsXixLxKtC5qeSG9E4J5RkGN57im31pcTzbNQnm5w",
                         "recoveryKey": "did:key:zQ3shunBKsXixLxKtC5qeSG9E4J5RkGN57im31pcTzbNQnm5w",
                         "handle": "alice.test", "service": "https://bsky.social",
                         "prev": None}, self.private)
        notes = plc._check_data_fields(genesis, 0)
        self.assertEqual(len(notes), 1)
        self.assertIn("reserved top-level domain", notes[0])


if __name__ == "__main__":
    unittest.main()
