"""did:plc: authority has to come from the log, not from the operation's own claim.

The walker that shipped in round 63 (`log_is_a_chain`) verified each operation's
signature against the rotation keys **that operation names**. Every operation
therefore authorised itself, and a forged operation that restates its own keys
passed. These tests pin the difference: the same bytes that convince a
self-checking walker are refused once authority is taken from the state before
the operation.

Keys and signatures here are minted locally with `cryptography` (secp256k1,
low-S normalised), so nothing depends on the fixture log.
"""
import base64
import unittest

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric import utils
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from uibc_core import did as did_module
from uibc_core import did_plc as plc

N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
SECP256K1_PREFIX = bytes([0xE7, 0x01])


def _did_key(public_key):
    numbers = public_key.public_numbers()
    x = numbers.x.to_bytes(32, "big")
    y = numbers.y.to_bytes(32, "big")
    return "did:key:z" + did_module._b58encode(SECP256K1_PREFIX + bytes([2 + (y[-1] & 1)]) + x)


def _key():
    private = ec.generate_private_key(ec.SECP256K1())
    return _did_key(private.public_key()), private


def _sign(operation, private):
    operation["sig"] = ""          # the digest is taken over the bytes without this field
    digest = plc.unsigned_digest(operation)
    der = private.sign(digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
    r, s = decode_dss_signature(der)
    if s > N // 2:
        s = N - s
    raw = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    operation["sig"] = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return operation


def _op(rotation_keys, prev=None, also=("at://alice.example.com",), extra=None):
    operation = {
        "type": "plc_operation",
        "rotationKeys": list(rotation_keys),
        "verificationMethods": {"atproto": rotation_keys[0]},
        "alsoKnownAs": list(also),
        "services": {},
        "prev": prev,
    }
    if extra:
        operation.update(extra)
    return operation


class TestTheGenesis(unittest.TestCase):
    def test_one_genesis_is_a_verified_log(self):
        key, private = _key()
        genesis = _sign(_op([key]), private)
        log = plc.verify_log(plc.identifier_from_operation(genesis), [genesis])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual(log["operations"], 1)
        self.assertEqual(log["rotation_keys"], [key])
        self.assertEqual(log["steps"][0]["type"], "create")

    def test_a_genesis_that_points_at_something_else_is_refused(self):
        key, private = _key()
        genesis = _sign(_op([key], prev="bafyreiexample"), private)
        log = plc.verify_log(plc.identifier_from_operation(genesis), [genesis])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("carrying a prev", log["detail"])

    def test_the_identifier_must_be_this_genesis(self):
        key, private = _key()
        genesis = _sign(_op([key]), private)
        other, others_private = _key()
        foreign = _sign(_op([other]), others_private)
        log = plc.verify_log(plc.identifier_from_operation(genesis), [foreign])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("not the one that created this identifier", log["detail"])

    def test_an_object_with_an_unknown_type_is_refused(self):
        key, private = _key()
        genesis = _sign(_op([key], extra={"type": "plc_something"}), private)
        log = plc.verify_log(plc.identifier_from_operation(genesis), [genesis])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("the specification defines", log["detail"])

    def test_a_tombstone_is_named_rather_than_misread(self):
        key, private = _key()
        genesis = _sign(_op([key], extra={"type": "plc_tombstone"}), private)
        log = plc.verify_log(plc.identifier_from_operation(genesis), [genesis])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("tombstone", log["detail"])

    def test_an_empty_log_is_refused(self):
        self.assertEqual(plc.verify_log("did:plc:" + "a" * 24, [])["state"], "INVALID")


class TestTheChain(unittest.TestCase):
    def setUp(self):
        self.key, self.private = _key()
        self.genesis = _sign(_op([self.key]), self.private)
        self.did = plc.identifier_from_operation(self.genesis)

    def test_create_then_update(self):
        update = _sign(_op([self.key], prev=plc.operation_cid(self.genesis),
                           also=("at://alice.example.org",)), self.private)
        log = plc.verify_log(self.did, [self.genesis, update])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual([s["type"] for s in log["steps"]], ["create", "update"])
        self.assertEqual(log["rotation_keys"], [self.key])

    def test_a_broken_prev_link_is_refused(self):
        update = _sign(_op([self.key], prev="bafyreinottheone"), self.private)
        log = plc.verify_log(self.did, [self.genesis, update])
        self.assertEqual(log["state"], "INVALID")
        self.assertEqual(log["steps"][-1]["position"], 1)
        self.assertIn("points at", log["detail"])

    def test_an_operation_without_a_prev_after_the_genesis_is_refused(self):
        update = _sign(_op([self.key], prev=None), self.private)
        log = plc.verify_log(self.did, [self.genesis, update])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("carries no 'prev'", log["detail"])

    def test_the_same_operation_twice_is_not_a_chain(self):
        """A repeat cannot survive the link check either -- the second copy still
        points at the genesis, which is no longer the operation before it -- so this
        is one refusal reachable by two rules, and the message says which fired."""
        update = _sign(_op([self.key], prev=plc.operation_cid(self.genesis)),
                       self.private)
        log = plc.verify_log(self.did, [self.genesis, update, update])
        self.assertEqual(log["state"], "INVALID")
        self.assertEqual(log["steps"][-1]["position"], 2)
        self.assertIn("points at", log["detail"])

    def test_a_published_cid_that_disagrees_is_refused(self):
        update = _sign(_op([self.key], prev=plc.operation_cid(self.genesis)),
                       self.private)
        log = plc.verify_log(self.did, [self.genesis, update],
                             published_cids=[plc.operation_cid(self.genesis), "bafyreiwrong"])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("not the published", log["detail"])


class TestRotation(unittest.TestCase):
    def setUp(self):
        self.old_key, self.old_private = _key()
        self.genesis = _sign(_op([self.old_key]), self.old_private)
        self.did = plc.identifier_from_operation(self.genesis)
        self.new_key, self.new_private = _key()

    def _rotate(self, signer_key, signer_private, new_keys):
        return _sign(_op(new_keys, prev=plc.operation_cid(self.genesis)),
                     signer_private)

    def test_a_rotate_derives_its_kind_from_changed_keys(self):
        rotate = self._rotate(self.old_key, self.old_private, [self.new_key])
        self.assertEqual(plc.operation_kind(rotate, [self.old_key], 1), "rotate")
        self.assertEqual(plc.operation_kind(rotate, [self.new_key], 1), "update")

    def test_rotate_then_sign_with_the_new_key(self):
        rotate = self._rotate(self.old_key, self.old_private, [self.new_key])
        update = _sign(_op([self.new_key], prev=plc.operation_cid(rotate)), self.new_private)
        log = plc.verify_log(self.did, [self.genesis, rotate, update])
        self.assertEqual(log["state"], "VERIFIED", log["detail"])
        self.assertEqual([s["type"] for s in log["steps"]], ["create", "rotate", "update"])
        self.assertEqual(log["rotation_keys"], [self.new_key])

    def test_a_key_rotated_away_cannot_sign_what_comes_after(self):
        rotate = self._rotate(self.old_key, self.old_private, [self.new_key])
        stale = _sign(_op([self.new_key], prev=plc.operation_cid(rotate)), self.old_private)
        log = plc.verify_log(self.did, [self.genesis, rotate, stale])
        self.assertEqual(log["state"], "INVALID")
        self.assertEqual(log["steps"][-1]["position"], 2)
        self.assertIn("verifies under none", log["detail"])

    def test_a_rotate_that_signs_itself_into_power_is_refused(self):
        """The exact attack the old walker missed: restate the keys, sign with the
        restated key, and every self-check passes."""
        forged = _sign(_op([self.new_key], prev=plc.operation_cid(self.genesis)),
                       self.new_private)
        # a single-operation check believes this operation...
        alone = plc.verify_operation(self.did, forged, genesis=False)
        self.assertEqual(alone["state"], "VERIFIED", alone["detail"])
        self.assertEqual(alone["signer"], self.new_key)
        # ...the log does not, because the key had no authority before it
        log = plc.verify_log(self.did, [self.genesis, forged])
        self.assertEqual(log["state"], "INVALID", log["detail"])
        self.assertEqual(log["steps"][-1]["position"], 1)
        self.assertIn("confers no authority", log["detail"])
        self.assertIn("verifies under none", log["detail"])
        self.assertIsNone(log["rotation_keys"])
        # and the named compatibility entry point refuses it too
        self.assertEqual(plc.log_is_a_chain([self.genesis, forged], self.did)["state"],
                         "INVALID")

    def test_an_operation_that_names_no_keys_is_refused_not_crashed(self):
        # a legitimate rotate: signed by the key that was in force before it
        rotate = _sign(_op([self.new_key], prev=plc.operation_cid(self.genesis)),
                       self.old_private)
        broken = _sign(_op([self.new_key], prev=plc.operation_cid(rotate)), self.new_private)
        broken["rotationKeys"] = self.new_key  # a string where a list belongs
        log = plc.verify_log(self.did, [self.genesis, rotate, broken])
        self.assertEqual(log["state"], "INVALID")
        self.assertIn("not a list of did:key strings", log["detail"])
        self.assertNotIn("Traceback", log["detail"])


class TestWhatTheWalkStillCannotSay(unittest.TestCase):
    def test_the_walk_names_its_own_limits(self):
        key, private = _key()
        genesis = _sign(_op([key]), private)
        log = plc.verify_log(plc.identifier_from_operation(genesis), [genesis])
        self.assertEqual(len(log["not_checked"]), 5)
        self.assertIn("whole log", " ".join(log["not_checked"]))
        self.assertNotIn("held the authority it claims", " ".join(log["not_checked"]))


if __name__ == "__main__":
    unittest.main()
