"""did:plc: how a log begins and how it ends.

Two refusals shipped before round 74 were false ones, both found by reading
the specification rather than by guessing:

* a `plc_tombstone` is a legitimate last operation -- it clears the data and
  retires the DID -- and the old walker refused the whole log because of the
  type string;
* the deprecated `create` genesis (`signingKey` / `recoveryKey` / `handle` /
  `service`) is what many existing identifiers hash, and the specification
  says validating software must support it; the old walker refused it as an
  unknown type.

A third gap was silence: the 7500-byte DAG-CBOR cap on operations was
written down in the specification and checked nowhere.

Keys and signatures are minted locally (secp256k1, low-S normalised).
"""
import unittest

from uibc_core import did_plc as plc

from tests.test_plc_authority import _key, _op, _sign


def _tombstone(prev, private):
    return _sign({"type": "plc_tombstone", "prev": prev}, private)


def _legacy(rotation_recovery, signing, private):
    operation = {
        "type": "create",
        "signingKey": signing,
        "recoveryKey": rotation_recovery,
        "handle": "alice.test",
        "service": "https://pds.example.test",
        "prev": None,
    }
    return _sign(operation, private)


class TestTheTombstone(unittest.TestCase):
    def setUp(self):
        self.recovery, self.recovery_private = _key()
        self.genesis = _sign(_op([self.recovery]), self.recovery_private)
        self.did = plc.identifier_from_operation(self.genesis)

    def _op_cid(self):
        return plc.operation_cid(self.genesis)

    def test_a_tombstone_at_the_end_verifies_and_says_the_did_is_retired(self):
        tombstone = _tombstone(self._op_cid(), self.recovery_private)
        log = plc.verify_log(self.did, [self.genesis, tombstone])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertTrue(log["tombstoned"])
        self.assertEqual([s["type"] for s in log["steps"]], ["create", "tombstone"])
        self.assertIn("tombstone", log["detail"])

    def test_nothing_may_follow_a_tombstone(self):
        tombstone = _tombstone(self._op_cid(), self.recovery_private)
        update = _sign(_op([self.recovery], prev=plc.operation_cid(tombstone)),
                       self.recovery_private)
        log = plc.verify_log(self.did, [self.genesis, tombstone, update])
        self.assertEqual(log["state"], "INVALID")
        self.assertEqual(log["steps"][-1]["position"], 2)
        self.assertIn("follows a tombstone", log["detail"])

    def test_a_log_cannot_begin_with_a_tombstone(self):
        tombstone = _tombstone("bafyreiprevious", self.recovery_private)
        log = plc.verify_log(plc.identifier_from_operation(tombstone), [tombstone])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("begins with a tombstone", log["detail"])

    def test_a_tombstone_needs_a_prev(self):
        tombstone = _tombstone(None, self.recovery_private)
        log = plc.verify_log(self.did, [self.genesis, tombstone])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("tombstone with no 'prev'", log["detail"])

    def test_a_key_rotated_away_cannot_retire_the_did(self):
        new_key, new_private = _key()
        rotate = _sign(_op([new_key], prev=self._op_cid()), self.recovery_private)
        tombstone = _tombstone(plc.operation_cid(rotate), self.recovery_private)
        log = plc.verify_log(self.did, [self.genesis, rotate, tombstone])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("verifies under none", log["detail"])

    def test_the_new_key_can_retire_it(self):
        new_key, new_private = _key()
        rotate = _sign(_op([new_key], prev=self._op_cid()), self.recovery_private)
        tombstone = _tombstone(plc.operation_cid(rotate), new_private)
        log = plc.verify_log(self.did, [self.genesis, rotate, tombstone])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertTrue(log["tombstoned"])
        self.assertEqual(log["steps"][-1]["signer"], new_key)

    def test_one_operation_cannot_answer_for_a_tombstone(self):
        tombstone = _tombstone(self._op_cid(), self.recovery_private)
        verdict = plc.verify_operation(self.did, tombstone, genesis=False)
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("only means something at the end of a log", verdict["detail"])


class TestTheLegacyGenesis(unittest.TestCase):
    def setUp(self):
        self.recovery, self.recovery_private = _key()
        self.signing, self.signing_private = _key()

    def _log_with_genesis(self, signer_private):
        genesis = _legacy(self.recovery, self.signing, self.recovery_private)
        did = plc.identifier_from_operation(genesis)
        update = _sign(_op([self.recovery], prev=plc.operation_cid(genesis)), signer_private)
        return genesis, did, update

    def test_the_legacy_genesis_verifies_and_binds_its_identifier(self):
        genesis = _legacy(self.recovery, self.signing, self.recovery_private)
        log = plc.verify_log(plc.identifier_from_operation(genesis), [genesis])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual(log["steps"][0]["type"], "create")
        self.assertEqual(log["rotation_keys"], [self.recovery, self.signing])
        self.assertEqual(log["steps"][0]["signer"], self.recovery)

    def test_the_recovery_key_can_sign_what_follows(self):
        genesis, did, update = self._log_with_genesis(self.recovery_private)
        log = plc.verify_log(did, [genesis, update])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual(log["steps"][1]["signer"], self.recovery)

    def test_the_signing_key_also_counts_as_a_key_of_that_identity(self):
        """Which of the two may sign what is policy, not bytes; the docstring and
        docs/PLC.md say both are taken as authority rather than one being guessed."""
        genesis, did, update = self._log_with_genesis(self.signing_private)
        log = plc.verify_log(did, [genesis, update])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual(log["steps"][1]["signer"], self.signing)

    def test_a_third_partys_key_is_not_authority_for_a_legacy_genesis(self):
        genesis, did, _ = self._log_with_genesis(self.recovery_private)
        stranger, stranger_private = _key()
        update = _sign(_op([self.recovery], prev=plc.operation_cid(genesis)), stranger_private)
        log = plc.verify_log(did, [genesis, update])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("verifies under none", log["detail"])

    def test_a_legacy_genesis_missing_a_field_is_refused_by_name(self):
        operation = _legacy(self.recovery, self.signing, self.recovery_private)
        del operation["service"]
        log = plc.verify_log(plc.identifier_from_operation(operation), [operation])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("'service'", log["detail"])

    def test_a_second_legacy_genesis_is_refused(self):
        genesis, did, _ = self._log_with_genesis(self.recovery_private)
        second = _legacy(self.recovery, self.signing, self.recovery_private)
        second["prev"] = plc.operation_cid(genesis)
        log = plc.verify_log(did, [genesis, second])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("legacy create", log["detail"])

    def test_one_operation_can_verify_a_legacy_genesis(self):
        genesis = _legacy(self.recovery, self.signing, self.recovery_private)
        verdict = plc.verify_operation(plc.identifier_from_operation(genesis), genesis)
        self.assertEqual(verdict["state"], "VERIFIED", verdict["detail"])
        self.assertEqual(verdict["signer"], self.recovery)


class TestTheSizeCap(unittest.TestCase):
    def setUp(self):
        self.key, self.private = _key()
        self.genesis = _sign(_op([self.key]), self.private)
        self.did = plc.identifier_from_operation(self.genesis)

    def _sized_update(self, target):
        """An update padded to (about) a given DAG-CBOR size.

        Round 79 taught this helper one thing: it used to pad with a 6500-character
        single alias segment, which is no longer a legal handle (63 characters per
        segment, 253 overall) -- and padding with a *legal* handle is impossible at this
        size, because 7500 bytes cannot be reached through a 253-character string. So
        the padding moved to the PDS endpoint, which the specification bounds by nothing
        but its type. Otherwise the size test would be measuring the handle judge.
        """
        pad = ""
        while True:
            update = _sign(_op([self.key], prev=plc.operation_cid(self.genesis),
                               extra={"services": {"atproto_pds": {
                                   "type": "AtprotoPersonalDataServer",
                                   "endpoint": "https://pds.bsky.social/" + pad}}}),
                           self.private)
            size = len(plc.encode_dag_cbor(update))
            if size >= target:
                return update, size
            pad += "x" * 64

    def test_an_operation_over_the_cap_is_refused_with_the_limit_named(self):
        update, size = self._sized_update(plc.MAX_OPERATION_BYTES + 500)
        self.assertGreater(size, plc.MAX_OPERATION_BYTES)
        log = plc.verify_log(self.did, [self.genesis, update])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("7500", log["detail"])

    def test_an_operation_just_under_the_cap_still_verifies(self):
        update, size = self._sized_update(plc.MAX_OPERATION_BYTES - 600)
        self.assertLessEqual(size, plc.MAX_OPERATION_BYTES)
        log = plc.verify_log(self.did, [self.genesis, update])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])

    def test_one_operation_refuses_an_oversized_operation_too(self):
        update, _ = self._sized_update(plc.MAX_OPERATION_BYTES + 500)
        verdict = plc.verify_operation(self.did, update, genesis=False)
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("7500", verdict["detail"])


if __name__ == "__main__":
    unittest.main()
