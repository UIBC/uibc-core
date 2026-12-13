"""did:plc: the rotation list is capped, deduplicated and ranked -- and says so.

Two rules the specification states in one breath were checked nowhere before this
round:

* "`rotationKeys` (array of strings): priority-ordered list of public keys in
  `did:key` encoding. must include least 1 key and at most 5 keys, with no
  duplication." -- a six-key list, or one key listed twice, passed every check;
* "the key used for the signature has a lower index in the `rotationKeys` array
  than the key that signed the to-be-invalidated operation" -- the recovery
  window's index half.

The clock half of that window is **not** implemented, and the function that does
the index half says so: the public 4-operation log in `tests/fixtures/plc_log.json`
carries no `createdAt` on any operation, so the 72 hours live in registry metadata
rather than in signed bytes.

Keys and signatures are minted locally (secp256k1, low-S normalised), so nothing
here depends on the fixture log except the one test that reads it to pin the
timestamp finding.
"""
import json
import os
import unittest

from uibc_core import did_plc as plc

from tests.test_plc_authority import _key, _op, _sign


def _log(operations):
    return plc.verify_log(plc.identifier_from_operation(operations[0]), operations)


class TestTheListIsCappedAndDeduplicated(unittest.TestCase):
    def setUp(self):
        self.key, self.private = _key()

    def test_six_rotation_keys_are_refused_at_the_genesis(self):
        keys = [_key()[0] for _ in range(6)]
        genesis = _sign(_op(keys), _key()[1])
        log = _log([genesis])
        self.assertEqual(log["state"], "INVALID")
        self.assertEqual(log["steps"][-1]["position"], 0)
        self.assertIn("lists 6 rotation keys", log["detail"])
        self.assertIn("at most 5", log["detail"])

    def test_five_rotation_keys_still_pass(self):
        """The cap is five, so five has to be legal: a test that only pins the refusal
        would let an off-by-one turn five into a refusal without noticing."""
        keys = [_key()[0] for _ in range(4)] + [self.key]
        genesis = _sign(_op(keys), self.private)
        log = _log([genesis])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual(len(log["rotation_keys"]), 5)

    def test_a_key_listed_twice_is_refused_and_named(self):
        keys = [self.key, self.key, _key()[0]]
        genesis = _sign(_op(keys), self.private)
        log = _log([genesis])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("lists", log["detail"])
        self.assertIn(self.key, log["detail"])
        self.assertIn("twice", log["detail"])

    def test_a_later_rotation_cannot_exceed_the_cap_either(self):
        """The cap applies to every operation, not just the genesis: a rotate that
        lists six keys would otherwise move the identity to a state the registry
        says it never holds."""
        genesis = _sign(_op([self.key]), self.private)
        six = [_key()[0] for _ in range(5)] + [_key()[0]]
        rotate = _sign(_op(six, prev=plc.operation_cid(genesis)), self.private)
        log = _log([genesis, rotate])
        self.assertEqual(log["state"], "INVALID")
        self.assertEqual(log["steps"][-1]["position"], 1)
        self.assertIn("at most 5", log["detail"])

    def test_the_single_operation_check_refuses_the_same_two_things(self):
        """verify_operation and verify_log must not disagree about the list."""
        keys = [_key()[0] for _ in range(6)]
        genesis = _sign(_op(keys), _key()[1])
        verdict = plc.verify_operation(plc.identifier_from_operation(genesis), genesis)
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("at most 5", verdict["detail"])
        repeated = _sign(_op([self.key, self.key]), self.private)
        verdict = plc.verify_operation(plc.identifier_from_operation(repeated), repeated)
        self.assertEqual(verdict["state"], "INVALID")
        self.assertIn("twice", verdict["detail"])


class TestTheRankIsVisible(unittest.TestCase):
    def setUp(self):
        self.first, self.first_private = _key()
        self.second, self.second_private = _key()
        self.genesis = _sign(_op([self.first, self.second]), self.first_private)
        self.did = plc.identifier_from_operation(self.genesis)

    def test_the_walk_reports_which_rank_signed_each_operation(self):
        update = _sign(_op([self.first, self.second], prev=plc.operation_cid(self.genesis)),
                       self.second_private)
        log = plc.verify_log(self.did, [self.genesis, update])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual([step["signer_index"] for step in log["steps"]], [0, 1])
        self.assertEqual([step["signer"] for step in log["steps"]], [self.first, self.second])

    def test_signer_index_says_none_when_no_listed_key_signed(self):
        stranger, stranger_private = _key()
        operation = _sign(_op([self.first], prev=plc.operation_cid(self.genesis)),
                          stranger_private)
        self.assertIsNone(plc.signer_index([self.first, self.second], operation))
        self.assertEqual(plc.signer_index([self.first, self.second], update_none()), None)

    def test_the_public_log_reports_rank_one(self):
        """The fixture's four operations are signed by the second of its two keys; the
        rank is a reading, not an assumption."""
        fixture = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures",
                                              "plc_log.json"), encoding="utf-8"))
        operations = [entry["operation"] for entry in fixture["entries"]]
        log = plc.verify_log(fixture["did"], operations)
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual({step["signer_index"] for step in log["steps"]}, {1})


def update_none():
    """A dict with no signature at all, for the None branch."""
    return {"type": "plc_operation", "rotationKeys": [], "verificationMethods": {},
            "alsoKnownAs": [], "services": {}, "prev": None}


class TestTheRecoveryWindowIsHalfDecided(unittest.TestCase):
    def setUp(self):
        self.top, self.top_private = _key()
        self.middle, self.middle_private = _key()
        self.bottom, self.bottom_private = _key()
        self.keys = [self.top, self.middle, self.bottom]
        self.genesis = _sign(_op(self.keys), self.top_private)
        self.did = plc.identifier_from_operation(self.genesis)
        self.genesis_cid = plc.operation_cid(self.genesis)

    def test_a_higher_ranked_key_may_rewrite(self):
        written = _sign(_op(self.keys, prev=self.genesis_cid), self.bottom_private)
        recovery = _sign(_op(self.keys, prev=self.genesis_cid), self.top_private)
        verdict = plc.rewrite_authority(self.keys, written, recovery)
        self.assertIs(verdict["allowed"], True)
        self.assertEqual((verdict["invalidated_index"], verdict["recovery_index"]), (2, 0))
        self.assertIn("above rank", verdict["reason"])

    def test_a_lower_ranked_key_may_not(self):
        written = _sign(_op(self.keys, prev=self.genesis_cid), self.top_private)
        recovery = _sign(_op(self.keys, prev=self.genesis_cid), self.bottom_private)
        verdict = plc.rewrite_authority(self.keys, written, recovery)
        self.assertIs(verdict["allowed"], False)
        self.assertIn("must rank above", verdict["reason"])

    def test_equal_rank_is_not_enough(self):
        """The rule is strictly "lower index": the same key cannot clobber itself."""
        written = _sign(_op(self.keys, prev=self.genesis_cid), self.middle_private)
        recovery = _sign(_op(self.keys, prev=self.genesis_cid), self.middle_private)
        self.assertIs(plc.rewrite_authority(self.keys, written, recovery)["allowed"], False)

    def test_an_unreadable_signature_is_not_a_refusal(self):
        """False means "rank is lower"; None means "could not read". Laundering the
        second into the first is the bug this whole repository keeps hunting."""
        written = _sign(_op(self.keys, prev=self.genesis_cid), self.top_private)
        stranger, stranger_private = _key()
        recovery = _sign(_op(self.keys, prev=self.genesis_cid), stranger_private)
        verdict = plc.rewrite_authority(self.keys, written, recovery)
        self.assertIsNone(verdict["allowed"])
        self.assertIsNone(verdict["recovery_index"])
        self.assertIn("rank is unknown", verdict["reason"])

    def test_no_key_in_force_is_unknown_not_false(self):
        verdict = plc.rewrite_authority([], self.genesis, self.genesis)
        self.assertIsNone(verdict["allowed"])
        self.assertIn("no ranking exists", verdict["reason"])

    def test_the_clock_half_is_declared_undecided(self):
        written = _sign(_op(self.keys, prev=self.genesis_cid), self.bottom_private)
        recovery = _sign(_op(self.keys, prev=self.genesis_cid), self.top_private)
        verdict = plc.rewrite_authority(self.keys, written, recovery)
        self.assertIs(verdict["window_decided"], False)
        self.assertEqual(len(verdict["not_checked"]), 2)
        self.assertIn("72 hours", " ".join(verdict["not_checked"]))
        self.assertEqual(len(plc.SPEC["not_checked"]), 5)
        self.assertIn("72-hour clock", " ".join(plc.SPEC["not_checked"]))

    def test_the_public_log_has_no_signed_timestamp_to_read(self):
        """Why the clock half is not implemented: the operations themselves carry no
        time. Checked on the real log, not asserted from memory."""
        fixture = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures",
                                              "plc_log.json"), encoding="utf-8"))
        for entry in fixture["entries"]:
            self.assertNotIn("createdAt", entry["operation"])


if __name__ == "__main__":
    unittest.main()
