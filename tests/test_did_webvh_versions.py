"""Selecting a version out of a verified did:webvh history.

DID Core 3.2.1, on the two parameters this exercises:

    versionId   "Identifies a specific version of a DID document to be resolved (the
                version ID could be sequential, or a UUID, or method-specific)."
    versionTime "Identifies a certain version timestamp of a DID document to be
                resolved. That is, the DID document that was valid for a DID at a
                certain time."

Round 95 made this build refuse both, because nothing here kept a history. That was
true of the document *and* false of one method: `did_webvh.verify_log` walks a
hash-chained log, builds every version while checking it, and then returned only the
last one. The history existed and was dropped.

So the same question now has two answers, decided by the method:

- `did:webvh`: the selector picks a version out of the verified history, and the
  result carries that version's `versionId` in document metadata;
- every other method here: one version exists, the current one, which is not a
  history, so the refusal from round 95 stands.
"""
import hashlib
import json
import unittest

from uibc_core import did, did_webvh, ed25519

SEED = bytes(range(32))
MULTIKEY = "z" + did._b58encode(did._ED25519_MULTICODEC + ed25519.publickey(SEED))


def _hash_data(proof, document):
    options = {k: v for k, v in proof.items() if k != "proofValue"}
    return (hashlib.sha256(did_webvh.jcs(options).encode()).digest()
            + hashlib.sha256(did_webvh.jcs(document).encode()).digest())


def _sign(document, created):
    proof = {"type": "DataIntegrityProof", "cryptosuite": "eddsa-jcs-2022",
             "created": created, "verificationMethod": MULTIKEY,
             "proofPurpose": "assertionMethod"}
    proof["proofValue"] = "z" + did._b58encode(ed25519.sign(SEED, _hash_data(proof, document)))
    return proof


def _state(scid, key_name):
    subject = "did:webvh:%s:example.com" % scid
    return {"@context": ["https://www.w3.org/ns/did/v1"], "id": subject,
            "verificationMethod": [{"id": subject + "#" + key_name, "type": "Multikey",
                                    "controller": subject,
                                    "publicKeyMultibase": MULTIKEY}]}


def _build_log():
    """A three-version log, each version declaring a different key."""
    entry = {"versionId": "{SCID}", "versionTime": "2026-01-01T00:00:00Z",
             "parameters": {"scid": "{SCID}", "updateKeys": [MULTIKEY],
                            "method": "did:webvh:1.0"},
             "state": _state("{SCID}", "key-1")}
    scid = did_webvh.scid_of(entry)
    first = json.loads(json.dumps(entry).replace("{SCID}", scid))
    first["versionId"] = "1-" + did_webvh.entry_hash(first, scid)
    first["proof"] = _sign(first, first["versionTime"])

    entries = [first]
    for number, (time, key_name) in enumerate(
            [("2026-01-02T00:00:00Z", "key-2"), ("2026-01-03T00:00:00Z", "key-3")], start=2):
        entry = {"versionId": "0-placeholder", "versionTime": time, "parameters": {},
                 "state": _state(scid, key_name)}
        entry["versionId"] = "%d-%s" % (
            number, did_webvh.entry_hash(entry, entries[-1]["versionId"]))
        entry["proof"] = _sign(entry, time)
        entries.append(entry)
    return scid, entries, "\n".join(json.dumps(e) for e in entries) + "\n"


SCID, ENTRIES, LOG = _build_log()
SUBJECT = "did:webvh:%s:example.com" % SCID
IDS = [e["versionId"] for e in ENTRIES]


def _fetcher(log=LOG):
    return lambda url, timeout: log


def _resolve(url, **kwargs):
    return did.resolve_with_metadata(url, fetcher=_fetcher(), **kwargs)


class TheHistoryIsNowKeptTest(unittest.TestCase):
    def test_verify_log_hands_back_every_version(self):
        result = did_webvh.verify_log(LOG, SUBJECT)
        self.assertEqual(result["versions"], 3)
        self.assertEqual(len(result["history"]), 3)
        self.assertEqual([e["versionId"] for e in result["history"]], IDS)

    def test_each_history_entry_carries_its_own_state(self):
        result = did_webvh.verify_log(LOG, SUBJECT)
        ids = [e["state"]["verificationMethod"][0]["id"].rsplit("#", 1)[1]
               for e in result["history"]]
        self.assertEqual(ids, ["key-1", "key-2", "key-3"])

    def test_the_history_and_the_latest_answer_agree(self):
        result = did_webvh.verify_log(LOG, SUBJECT)
        self.assertEqual(result["history"][-1], result["latest"])


class VersionIdSelectsTest(unittest.TestCase):
    def test_the_first_version_can_be_resolved_after_the_log_moved_on(self):
        result = _resolve(SUBJECT + "?versionId=" + IDS[0])
        self.assertTrue(result.ok)
        self.assertEqual(result.did_document["verificationMethod"][0]["id"], SUBJECT + "#key-1")

    def test_the_metadata_says_which_version_came_back(self):
        # 7.1.3's `versionId` is "a string"; here it is the id the log actually carries.
        result = _resolve(SUBJECT + "?versionId=" + IDS[1])
        self.assertEqual(result.did_document_metadata["versionId"], IDS[1])

    def test_no_version_id_means_the_current_document(self):
        result = _resolve(SUBJECT)
        self.assertEqual(result.did_document, ENTRIES[-1]["state"])
        self.assertNotIn("versionId", result.did_document_metadata)

    def test_an_unknown_version_id_is_not_found_and_lists_what_exists(self):
        result = _resolve(SUBJECT + "?versionId=99-abc")
        self.assertEqual(result.error, "notFound")
        detail = result.did_resolution_metadata["uibcDetail"]
        self.assertIn("99-abc", detail)
        for known in IDS:
            self.assertIn(known, detail)

    def test_a_version_id_is_compared_as_an_opaque_string(self):
        # 3.2.1: "the version ID could be sequential, or a UUID, or method-specific".
        # Parsing the number out would make "01-…" and "1-…" the same version.
        with self.assertRaises(did.VersionNotFound):
            did.select_version([{"versionId": "1-x", "versionTime": "2026-01-01T00:00:00Z"}],
                               version_id="01-x")

    def test_resolve_also_honours_the_selector(self):
        state = did.resolve(SUBJECT + "?versionId=" + IDS[0], fetcher=_fetcher())
        self.assertEqual(state["verificationMethod"][0]["id"], SUBJECT + "#key-1")

    def test_resolve_raises_for_an_unknown_version(self):
        with self.assertRaises(did.VersionNotFound):
            did.resolve(SUBJECT + "?versionId=9-x", fetcher=_fetcher())


class VersionTimeSelectsTest(unittest.TestCase):
    def test_a_time_between_versions_gets_the_one_that_was_valid_then(self):
        # "the DID document that was valid for a DID at a certain time": version 2
        # was valid from 2026-01-02 until version 3 replaced it.
        result = _resolve(SUBJECT + "?versionTime=2026-01-02T12:00:00Z")
        self.assertTrue(result.ok)
        self.assertEqual(result.did_document_metadata["versionId"], IDS[1])
        self.assertEqual(result.did_document["verificationMethod"][0]["id"], SUBJECT + "#key-2")

    def test_the_exact_instant_of_a_version_belongs_to_that_version(self):
        result = _resolve(SUBJECT + "?versionTime=2026-01-02T00:00:00Z")
        self.assertEqual(result.did_document_metadata["versionId"], IDS[1])

    def test_a_time_after_the_last_version_gets_the_last_one(self):
        result = _resolve(SUBJECT + "?versionTime=2027-01-01T00:00:00Z")
        self.assertEqual(result.did_document_metadata["versionId"], IDS[-1])

    def test_a_time_before_the_inception_is_not_found_and_names_the_earliest(self):
        result = _resolve(SUBJECT + "?versionTime=2025-01-01T00:00:00Z")
        self.assertEqual(result.error, "notFound")
        detail = result.did_resolution_metadata["uibcDetail"]
        self.assertIn(IDS[0], detail)
        self.assertIn("2026-01-01T00:00:00Z", detail)

    def test_select_version_unit_level(self):
        history = [{"versionId": "1-a", "versionTime": "2026-01-01T00:00:00Z"},
                   {"versionId": "2-b", "versionTime": "2026-01-02T00:00:00Z"}]
        self.assertEqual(did.select_version(history, version_time="2026-01-01T00:00:00Z")
                         ["versionId"], "1-a")
        self.assertEqual(did.select_version(history, version_time="2026-02-01T00:00:00Z")
                         ["versionId"], "2-b")
        with self.assertRaises(did.VersionNotFound):
            did.select_version(history, version_time="2025-12-31T23:59:59Z")


class BothSelectorsTest(unittest.TestCase):
    def test_two_selectors_are_still_refused_even_on_a_versioned_method(self):
        # Round 95's reason holds: 3.2.1 gives no rule for "version 1 at time T".
        result = _resolve(SUBJECT + "?versionId=%s&versionTime=2026-01-02T00:00:00Z" % IDS[0])
        self.assertEqual(result.error, "notFound")
        self.assertIn("no rule for combining",
                      result.did_resolution_metadata["uibcDetail"])

    def test_a_hashlink_is_still_refused_on_a_versioned_method(self):
        result = _resolve(SUBJECT + "?hl=hl:sha-256:z2LC")
        self.assertEqual(result.error, "notFound")


class TheOtherFunctionsTest(unittest.TestCase):
    def test_representation_streams_the_selected_version(self):
        stream = did.resolve_representation(
            SUBJECT + "?versionId=" + IDS[0], fetcher=_fetcher())
        self.assertTrue(stream.ok)
        self.assertIn(b"#key-1", stream.did_document_stream)
        self.assertNotIn(b"#key-3", stream.did_document_stream)

    def test_dereference_reads_a_fragment_of_the_selected_version(self):
        result = did.dereference(SUBJECT + "?versionId=" + IDS[0] + "#key-1",
                                 fetcher=_fetcher())
        self.assertTrue(result.ok)
        self.assertEqual(json.loads(result.content_stream)["id"], SUBJECT + "#key-1")

    def test_dereference_does_not_find_a_later_version_s_key_in_an_older_state(self):
        result = did.dereference(SUBJECT + "?versionId=" + IDS[0] + "#key-3",
                                 fetcher=_fetcher())
        self.assertEqual(result.error, "notFound")

    def test_an_unversioned_method_still_refuses(self):
        # did:web has one version, which is not a history: the round-95 refusal stands.
        web = did.resolve_with_metadata(
            "did:web:alice.example?versionId=1",
            fetcher=lambda url, timeout: {"id": "did:web:alice.example"})
        self.assertEqual(web.error, "notFound")
        self.assertIn("no version history",
                      web.did_resolution_metadata["uibcDetail"])

    def test_the_helper_names_the_method_that_keeps_no_history(self):
        with self.assertRaises(did.VersionNotFound) as caught:
            did._selected_version(did.did_url("did:web:alice.example?versionId=1"),
                                  fetcher=lambda url, timeout: {"id": "did:web:alice.example"})
        self.assertIn("web", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
