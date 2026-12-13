"""did:plc: two transformations that look safe and are not.

Normalizing an identifier to lower case is a SHOULD the specification states plainly
("the entire identifier is lower-case (and should be normalized to lower-case)"), and
converting a legacy `create` genesis to the regular shape is described as
"relatively straight-forward". Both are true and both hide a trap:

* normalization is not applied silently inside verification, because a reader that
  lower-cases its input reports a DID its caller never wrote;
* a converted legacy operation **no longer verifies** (the signature covers the legacy
  bytes) and **no longer hashes to the identifier** (the DID is the digest of those
  bytes), which is precisely why the legacy format has to be supported instead of
  converted away.

The measurements below are computed, not asserted from memory.
"""
import unittest

from uibc_core import did_plc as plc

from tests.test_plc_authority import _key, _op, _sign


def _legacy(signing, recovery, private, handle="alice.bsky.social",
            service="https://pds.example.org"):
    return _sign({"type": "create", "signingKey": signing, "recoveryKey": recovery,
                  "handle": handle, "service": service, "prev": None}, private)


class TestNormalizationIsANamedStep(unittest.TestCase):
    def test_an_upper_case_identifier_normalizes(self):
        verdict = plc.normalize_identifier("DID:PLC:EWVI7NXZYOUN6ZHXRHS64OIZ")
        self.assertEqual(verdict["did"], "did:plc:ewvi7nxzyoun6zhxrhs64oiz")
        self.assertTrue(verdict["changed"])
        self.assertIn("should be normalized", verdict["note"])

    def test_an_already_lower_identifier_is_unchanged(self):
        verdict = plc.normalize_identifier("did:plc:ewvi7nxzyoun6zhxrhs64oiz")
        self.assertFalse(verdict["changed"])
        self.assertIn("changed nothing", verdict["note"])

    def test_wrong_length_stays_wrong_after_normalizing(self):
        with self.assertRaises(plc.PlcError):
            plc.normalize_identifier("DID:PLC:EWVI7NXZYOUN6ZHXRHS64OIZX")

    def test_a_digit_outside_the_alphabet_stays_invalid(self):
        """Lower-casing cannot fix `0`, `1`, `8` or `9`: they are not in the base32
        alphabet at all (letters `l` and `i` are), so normalization is not a repair."""
        with self.assertRaises(plc.PlcError):
            plc.normalize_identifier("DID:PLC:EWVI7NXZYOUN6ZHXRHS64OI0")

    def test_verification_does_not_normalize_behind_the_callers_back(self):
        key, private = _key()
        genesis = _sign(_op([key]), private)
        did = plc.identifier_from_operation(genesis)
        verdict = plc.verify_operation(did.upper().replace("DID:PLC:", "did:plc:"), genesis)
        self.assertEqual(verdict["state"], "INVALID")
        normalized = plc.normalize_identifier("DID:PLC:" + did[len("did:plc:"):].upper())
        self.assertEqual(normalized["did"], did)
        verdict = plc.verify_operation(normalized["did"], genesis)
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])


class TestTheConversionIsAReadingAid(unittest.TestCase):
    def setUp(self):
        self.signing, self.signing_private = _key()
        self.recovery, self.recovery_private = _key()
        self.legacy = _legacy(self.signing, self.recovery, self.signing_private)

    def test_the_fields_map_as_the_specification_describes(self):
        converted = plc.from_legacy(self.legacy)["operation"]
        self.assertEqual(converted["type"], "plc_operation")
        self.assertEqual(converted["rotationKeys"], [self.recovery, self.signing])
        self.assertEqual(converted["verificationMethods"], {"atproto": self.signing})
        self.assertEqual(converted["alsoKnownAs"], ["at://alice.bsky.social"])
        self.assertEqual(converted["services"],
                         {"atproto_pds": {"type": "AtprotoPersonalDataServer",
                                          "endpoint": "https://pds.example.org"}})
        self.assertIsNone(converted["prev"])
        self.assertEqual(converted["sig"], self.legacy["sig"])

    def test_the_identifier_changes_and_the_conversion_says_so(self):
        """Measured, not assumed: the two digests are different, and that difference is
        the reason the legacy format exists in the registries."""
        result = plc.from_legacy(self.legacy)
        self.assertTrue(result["identifier_changed"])
        self.assertEqual(result["legacy_identifier"],
                         plc.identifier_from_operation(self.legacy))
        self.assertEqual(result["converted_identifier"],
                         plc.identifier_from_operation(result["operation"]))
        self.assertNotEqual(result["legacy_identifier"], result["converted_identifier"])

    def test_the_converted_operation_does_not_verify(self):
        """The signature covers the legacy bytes; converted bytes are other bytes."""
        converted = plc.from_legacy(self.legacy)["operation"]
        verdict = plc.verify_operation(plc.identifier_from_operation(self.legacy),
                                       converted, genesis=False)
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("signature", verdict["detail"])

    def test_the_converted_shape_is_nonetheless_well_formed(self):
        """It is a reading aid, not a lie: the fields it carries pass the same
        shape checks a real operation would."""
        converted = plc.from_legacy(self.legacy)["operation"]
        self.assertEqual(plc._check_data_fields(converted, 0), [])
        self.assertTrue(plc.is_identifier(
            plc.identifier_from_operation(converted)[len("did:plc:"):]))

    def test_the_result_names_its_own_three_limits(self):
        result = plc.from_legacy(self.legacy)
        self.assertEqual(len(result["notes"]), 3)
        joined = " ".join(result["notes"])
        self.assertIn("will not verify", joined)
        self.assertIn("different DID", joined)
        self.assertIn("registry policy", joined)

    def test_a_regular_operation_is_not_convertible(self):
        key, private = _key()
        regular = _sign(_op([key]), private)
        with self.assertRaises(plc.PlcError):
            plc.from_legacy(regular)

    def test_an_incomplete_legacy_genesis_is_refused(self):
        broken = dict(self.legacy)
        broken.pop("service")
        with self.assertRaises(plc.PlcError) as caught:
            plc.from_legacy(broken)
        self.assertIn("service", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
