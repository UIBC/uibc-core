"""did:plc: the four data fields have types, and a SHOULD is not a MUST.

Every one of these shapes was previously accepted, because `_check_shape` only asked
whether the field was *present*:

* ``services`` as a string, or an entry missing ``endpoint``;
* ``verificationMethods`` as a list, or a value that is not a ``did:key``;
* ``alsoKnownAs`` as a bare string instead of a list;
* a legacy genesis whose ``handle`` carries ``at://``.

The specification also says service ids "should not include a `#` prefix", and an
``alsoKnownAs`` entry is a URI. Those are SHOULDs described in prose, so they come
back as ``advisories`` rather than refusals: a verifier that refuses on a SHOULD
rejects logs a registry accepted, which is the same class of error as the two false
refusals rounds 73 and 74 removed.

Keys and signatures are minted locally (secp256k1, low-S normalised).
"""
import json
import os
import unittest

from uibc_core import did_plc as plc

from tests.test_plc_authority import _key, _op, _sign


ED25519 = "did:key:z6MkiTBz1ymuepAQ4HEHYSF1H8quG5GLVVQR3djdX3mDooWp"


def _signed(keys, private, **fields):
    operation = _op(keys)
    operation.update(fields)
    return _sign(operation, private)


class TestTheMustsAreRefused(unittest.TestCase):
    def setUp(self):
        self.key, self.private = _key()

    def _verdict(self, operation):
        return plc.verify_operation(plc.identifier_from_operation(operation), operation)

    def test_services_as_a_string_is_refused(self):
        verdict = self._verdict(_signed([self.key], self.private, services="https://pds.test"))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("services is not a map", verdict["detail"])

    def test_a_service_without_an_endpoint_is_refused(self):
        verdict = self._verdict(_signed([self.key], self.private,
                                        services={"atproto_pds": {"type": "PDS"}}))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("no 'endpoint' string", verdict["detail"])

    def test_a_service_endpoint_that_is_not_a_string_is_refused(self):
        verdict = self._verdict(_signed([self.key], self.private,
                                        services={"pds": {"type": "PDS", "endpoint": 7}}))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("no 'endpoint' string", verdict["detail"])
        self.assertIn("'pds'", verdict["detail"])

    def test_verification_methods_as_a_list_is_refused(self):
        verdict = self._verdict(_signed([self.key], self.private,
                                        verificationMethods=[self.key]))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("verificationMethods is not a map", verdict["detail"])

    def test_a_verification_method_that_is_not_a_did_key_is_refused(self):
        verdict = self._verdict(_signed([self.key], self.private,
                                        verificationMethods={"atproto": "ssh-rsa AAAAB3"}))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("is not a did:key string", verdict["detail"])
        self.assertIn("'atproto'", verdict["detail"])

    def test_a_verification_method_that_does_not_decode_is_refused(self):
        verdict = self._verdict(_signed([self.key], self.private,
                                        verificationMethods={"atproto": "did:key:z0OIl"}))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("not a syntactically valid did:key", verdict["detail"])

    def test_also_known_as_as_a_string_is_refused(self):
        verdict = self._verdict(_signed([self.key], self.private,
                                        alsoKnownAs="at://alice.test"))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("alsoKnownAs is not a list", verdict["detail"])

    def test_also_known_as_holding_a_number_is_refused(self):
        verdict = self._verdict(_signed([self.key], self.private,
                                        alsoKnownAs=["at://alice.test", 3]))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("non-string entry", verdict["detail"])

    def test_an_ed25519_verification_method_is_accepted(self):
        """`verificationMethods` keys may be any syntactically valid did:key, so an
        Ed25519 key -- which this module cannot use for rotation -- must pass."""
        verdict = self._verdict(_signed([self.key], self.private,
                                        verificationMethods={"atproto": ED25519}))
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertEqual(verdict["advisories"], [])

    def test_the_same_rules_apply_inside_a_log(self):
        genesis = _signed([self.key], self.private, services={"pds": {"type": "PDS"}})
        log = plc.verify_log(plc.identifier_from_operation(genesis), [genesis])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("services['pds']", log["detail"])


class TestTheShouldsAreAdvisories(unittest.TestCase):
    def setUp(self):
        self.key, self.private = _key()

    def _verdict(self, operation):
        return plc.verify_operation(plc.identifier_from_operation(operation), operation)

    def test_a_hash_in_a_service_id_does_not_refuse_but_is_reported(self):
        """"The service id strings should not include a `#` prefix" -- a SHOULD."""
        verdict = self._verdict(_signed([self.key], self.private,
                                        services={"#atproto_pds": {"type": "PDS",
                                                                   "endpoint": "https://pds.test"}}))
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertEqual(len(verdict["advisories"]), 1)
        self.assertIn("carries a '#'", verdict["advisories"][0])

    def test_an_endpoint_that_is_neither_http_nor_https_is_an_advisory(self):
        verdict = self._verdict(_signed([self.key], self.private,
                                        services={"pds": {"type": "PDS",
                                                          "endpoint": "ftp://pds.test"}}))
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertIn("not an http(s) URL", " ".join(verdict["advisories"]))

    def test_an_also_known_as_entry_without_a_scheme_is_an_advisory(self):
        verdict = self._verdict(_signed([self.key], self.private,
                                        alsoKnownAs=["alice.test"]))
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertIn("has no scheme", " ".join(verdict["advisories"]))

    def test_advisories_are_counted_by_position_in_a_walk(self):
        genesis = _signed([self.key], self.private, alsoKnownAs=["alice.test"])
        update = _sign(_op([self.key], prev=plc.operation_cid(genesis),
                           also=["at://alice.test"]), self.private)
        log = plc.verify_log(plc.identifier_from_operation(genesis), [genesis, update])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        # Round 79: `alice.test` is syntax-valid and ends in a *reserved* TLD, which the
        # handle specification says "should not fail syntax validation" but "must
        # immediately fail any attempt at registration, resolution". So a genesis that
        # used to be clean now carries exactly that one advisory -- and the update
        # carries it too, because it repeats the same alias.
        self.assertEqual(len(log["advisories"]), 2)
        self.assertIn("operation 0", log["advisories"][0])
        self.assertIn("has no scheme", log["advisories"][0])
        self.assertIn("operation 1", log["advisories"][1])
        self.assertIn("reserved top-level domain", log["advisories"][1])
        self.assertEqual(len(log["steps"][1]["advisories"]), 1)

    def test_the_public_log_carries_no_advisories(self):
        """A reading, not an assumption: the 4 published operations break no SHOULD."""
        fixture = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures",
                                             "plc_log.json"), encoding="utf-8"))
        operations = [entry["operation"] for entry in fixture["entries"]]
        log = plc.verify_log(fixture["did"], operations)
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual(log["advisories"], [])


class TestTheLegacyGenesisFields(unittest.TestCase):
    def setUp(self):
        self.key, self.private = _key()

    def _genesis(self, **fields):
        operation = {"type": "create", "signingKey": self.key, "recoveryKey": self.key,
                     "handle": "alice.test", "service": "https://pds.test", "prev": None}
        operation.update(fields)
        return _sign(operation, self.private)

    def _verdict(self, operation):
        return plc.verify_operation(plc.identifier_from_operation(operation), operation)

    def test_a_handle_with_a_scheme_is_refused(self):
        """The legacy field is a bare handle: "bare handle, with no `at://` prefix"."""
        verdict = self._verdict(self._genesis(handle="at://alice.test"))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("carries a scheme", verdict["detail"])

    def test_a_service_that_is_not_a_url_is_refused(self):
        verdict = self._verdict(self._genesis(service="pds.test"))
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("is not a URL", verdict["detail"])

    def test_a_service_that_is_not_http_is_an_advisory(self):
        verdict = self._verdict(self._genesis(service="ftp://pds.test"))
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertIn("not http(s)", " ".join(verdict["advisories"]))

    def test_the_bare_handle_and_https_service_pass_clean(self):
        verdict = self._verdict(self._genesis())
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        # was `[]` before round 79; `alice.test` is now correctly reported as reserved
        self.assertEqual(len(verdict["advisories"]), 1)
        self.assertIn("reserved top-level domain", verdict["advisories"][0])

    def test_a_syntax_valid_handle_on_a_real_domain_is_still_clean(self):
        verdict = self._verdict(self._genesis(handle="alice.bsky.social"))
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertEqual(verdict["advisories"], [])


if __name__ == "__main__":
    unittest.main()
