"""did:plc: render the DID document, and compare it with the one the registry serves.

The specification says the state "is sufficient to render a valid DID document" and
lists what goes where, but the shapes -- which context URIs, whether a
`verificationMethod` id carries the DID, whether a `service` id does -- are not
spelled out. They were read off the document `plc.directory` serves for the fixture
identifier (`tests/fixtures/plc_document.json`, fetched 2026-12-13 with a
User-Agent) and are asserted here field for field, so an implementation that drifts
has to argue with another implementation's output rather than with our memory.

This is an external cross-check, not a self-proof: the registry's document is
somebody else's encoder, and the equality below is the reading.
"""
import json
import os
import unittest

from uibc_core import did_plc as plc

from tests.test_plc_authority import _key, _op, _sign


def _fixture(name):
    path = os.path.join(os.path.dirname(__file__), "fixtures", name)
    return json.load(open(path, encoding="utf-8"))


def _log():
    fixture = _fixture("plc_log.json")
    return fixture["did"], [entry["operation"] for entry in fixture["entries"]]


ED25519 = "did:key:z6MkiTBz1ymuepAQ4HEHYSF1H8quG5GLVVQR3djdX3mDooWp"


def _signed(keys, private, **fields):
    operation = _op(keys)
    operation.update(fields)
    return _sign(operation, private)


class TestAgainstTheRegistryDocument(unittest.TestCase):
    def test_the_rendered_document_equals_the_served_one(self):
        did, operations = _log()
        rendered = plc.document(did, operations)
        self.assertEqual(rendered["document"], _fixture("plc_document.json"))
        self.assertEqual(rendered["notes"], [])

    def test_the_context_list_is_the_one_the_registry_builds(self):
        """Only what is needed: did/v1 and multikey/v1 always, then one suite per key type
        actually present, in that order."""
        did, operations = _log()
        context = plc.document(did, operations)["document"]["@context"]
        self.assertEqual(context, [
            "https://www.w3.org/ns/did/v1",
            "https://w3id.org/security/multikey/v1",
            "https://w3id.org/security/suites/secp256k1-2019/v1",
            "https://w3id.org/security/suites/ecdsa-2019/v1",
        ])

    def test_a_secp256k1_only_document_adds_no_ecdsa_context(self):
        key, private = _key()
        genesis = _signed([key], private, verificationMethods={"atproto": key})
        rendered = plc.document(plc.identifier_from_operation(genesis), [genesis])
        self.assertEqual(rendered["document"]["@context"], [
            "https://www.w3.org/ns/did/v1",
            "https://w3id.org/security/multikey/v1",
            "https://w3id.org/security/suites/secp256k1-2019/v1",
        ])

    def test_verification_method_ids_carry_the_did_and_service_ids_do_not(self):
        """The asymmetry is in the served document, so it is pinned rather than tidied."""
        did, operations = _log()
        document = plc.document(did, operations)["document"]
        for method in document["verificationMethod"]:
            self.assertTrue(method["id"].startswith(did + "#"))
            self.assertEqual(method["controller"], did)
            self.assertEqual(method["type"], "Multikey")
            self.assertFalse(method["publicKeyMultibase"].startswith("did:key:"))
        for service in document["service"]:
            self.assertTrue(service["id"].startswith("#"))
            self.assertNotIn(did, service["id"])

    def test_rotation_keys_are_not_in_the_document(self):
        """"`rotationKeys` … not included in DID document" -- the rotation keys control the
        identity and are deliberately not published."""
        did, operations = _log()
        rendered = plc.document(did, operations)
        self.assertNotIn("rotationKeys", rendered)
        text = json.dumps(rendered["document"])
        self.assertNotIn("rotationKeys", text)
        keys = plc.verify_log(did, operations)["rotation_keys"]
        for key in keys:
            self.assertNotIn(key, text)


class TestTheDocumentIsOnlyRenderedForVerifiedLogs(unittest.TestCase):
    def test_an_invalid_log_yields_no_document(self):
        did, operations = _log()
        broken = [dict(entry) for entry in operations]
        broken[2] = dict(broken[2], alsoKnownAs=["at://tampered.example"])
        with self.assertRaises(plc.PlcError) as caught:
            plc.document(did, broken)
        self.assertIn("does not verify", str(caught.exception))

    def test_a_tombstoned_log_yields_no_document(self):
        """A tombstone "clears all of the data fields" and retires the DID, so nothing is
        left to render -- and saying so is different from rendering an empty document."""
        key, private = _key()
        genesis = _sign(_op([key]), private)
        tombstone = _sign({"type": "plc_tombstone", "prev": plc.operation_cid(genesis)},
                          private)
        with self.assertRaises(plc.PlcError) as caught:
            plc.document(plc.identifier_from_operation(genesis), [genesis, tombstone])
        self.assertIn("retired by a tombstone", str(caught.exception))

    def test_the_document_carries_its_own_limit(self):
        did, operations = _log()
        rendered = plc.document(did, operations)
        self.assertEqual(len(rendered["not_checked"]), 2)
        self.assertIn("registry serves", " ".join(rendered["not_checked"]))


class TestTheLegacyGenesisRenders(unittest.TestCase):
    def setUp(self):
        self.key, self.private = _key()
        self.genesis = _sign({"type": "create", "signingKey": self.key,
                              "recoveryKey": self.key, "handle": "alice.test",
                              "service": "https://pds.test", "prev": None}, self.private)
        self.did = plc.identifier_from_operation(self.genesis)

    def test_the_bare_handle_becomes_an_at_uri(self):
        document = plc.document(self.did, [self.genesis])["document"]
        self.assertEqual(document["alsoKnownAs"], ["at://alice.test"])

    def test_the_service_string_becomes_one_endpoint(self):
        document = plc.document(self.did, [self.genesis])["document"]
        self.assertEqual(document["service"],
                         [{"id": "#atproto_pds", "type": "AtprotoPersonalDataServer",
                           "serviceEndpoint": "https://pds.test"}])

    def test_the_signing_key_becomes_the_atproto_method(self):
        document = plc.document(self.did, [self.genesis])["document"]
        self.assertEqual(document["verificationMethod"][0]["id"], self.did + "#atproto")
        self.assertEqual(document["verificationMethod"][0]["publicKeyMultibase"],
                         self.key[len("did:key:"):])

    def test_the_inferred_type_is_named_as_an_inference(self):
        """The legacy bytes carry no service type; naming it is a fill-in, and the result
        says so instead of presenting it as the operation's own string."""
        notes = plc.document(self.did, [self.genesis])["notes"]
        self.assertEqual(len(notes), 1)
        self.assertIn("no service type string", notes[0])


class TestAnUnknownKeyTypeIsNamedNotRefused(unittest.TestCase):
    def test_a_key_type_this_build_cannot_name_renders_with_a_note(self):
        key, private = _key()
        genesis = _signed([key], private,
                          verificationMethods={"atproto": key, "other": ED25519})
        rendered = plc.document(plc.identifier_from_operation(genesis), [genesis])
        self.assertEqual(len(rendered["notes"]), 1)
        self.assertIn("suite context", rendered["notes"][0])
        self.assertEqual(len(rendered["document"]["verificationMethod"]), 2)


if __name__ == "__main__":
    unittest.main()
