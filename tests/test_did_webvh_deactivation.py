"""A deactivated did:webvh: the flag is read, kept, and obeyed.

The method specification is explicit, and it is three separate MUSTs:

    To deactivate a did:webvh DID per the [DID-CORE] specification, the DID
    Controller MUST add to the DID log entry parameters the property name and
    value "deactivated": true. Once done, a resolver MUST NOT return the DIDDoc
    and MUST include "deactivated": true in the DID Resolution Metadata.
    ...
    To resolve a prior version of a deactivated did:webvh DID, a client can use
    the appropriate DID Resolution query parameters versionId, versionTime ...
    When such a DID is resolved in this way, the DID Resolution Metadata MUST
    include the property name and value "deactivated": true.

And the parameter table: "deactivated: A JSON boolean ... Defaults to false if not
set in the first DID log entry. If set to true, the DID is considered deactivated
and no further updates to the DID are permitted."

Before this round nothing in this build read `parameters.deactivated` at all: the
flag was neither validated, nor kept per version, nor obeyed on the way out. A log
that said "deactivated" resolved exactly like a live one.

Three things are pinned here: the flag is typed and propagated, an update after it
is refused, and every way out of the resolver obeys it -- while a *prior* version,
which the specification explicitly allows to be resolved, still comes back and
carries the flag.
"""
import json
import unittest

from uibc_core import did, did_webvh
from tests.test_did_webvh_versions import IDS, LOG, SUBJECT, _sign

ENTRIES = [json.loads(line) for line in LOG.strip().splitlines()]


def _chain(entries):
    """Re-hash and re-sign every entry from position 2 on, so the log verifies again.

    Any edit to an earlier entry moves the hash chain, so each later `versionId` has
    to be recomputed from a *copy* without its own old value -- `entry_hash` covers
    the entry's bytes, `versionId` included.
    """
    for index in range(1, len(entries)):
        entry = dict(entries[index])
        # the old proof is part of the bytes `_sign` hashes, so a re-sign of an
        # already-signed entry has to drop it first
        entry.pop("proof", None)
        entry["versionId"] = "0-placeholder"
        number = index + 1
        entry["versionId"] = "%d-%s" % (
            number, did_webvh.entry_hash(entry, entries[index - 1]["versionId"]))
        entry["proof"] = _sign(entry, entry["versionTime"])
        entries[index] = entry
    return entries


def _log_with(deactivation_index, extra_after=None):
    """The three-version log, with `deactivated: true` added at `deactivation_index`
    (1-based), and optionally one more entry after it."""
    entries = [json.loads(json.dumps(entry)) for entry in ENTRIES]
    entry = entries[deactivation_index - 1]
    entry["parameters"] = dict(entry.get("parameters") or {}, deactivated=True)
    entries = _chain(entries)
    if extra_after is not None:
        extra = json.loads(json.dumps(entries[-1]))
        extra.pop("proof", None)
        extra["parameters"] = {}
        extra["versionTime"] = "2026-02-01T00:00:00Z"
        extra["versionId"] = "0-placeholder"
        entries.append(extra)
        entries = _chain(entries)
    return "\n".join(json.dumps(e) for e in entries) + "\n"


def _fetcher(log):
    return lambda url, timeout: log


class TheLogSaysSoTest(unittest.TestCase):
    def test_the_flag_is_read_and_reported(self):
        verdict = did_webvh.verify_log(_log_with(3), SUBJECT)
        self.assertTrue(verdict["deactivated"])
        self.assertEqual([e["deactivated"] for e in verdict["history"]],
                         [False, False, True])

    def test_a_deactivation_cannot_sit_in_the_middle_of_a_log(self):
        # "no further updates to the DID are permitted": an entry after the deactivated
        # one is not a later version, so a log that continues past it is refused. This
        # measures the same rule as the update test below from the other side.
        with self.assertRaises(did_webvh.WebVHError) as caught:
            did_webvh.verify_log(_log_with(2), SUBJECT)
        self.assertIn("no longer subject to updates", str(caught.exception))

    def test_a_live_log_says_false(self):
        self.assertFalse(did_webvh.verify_log(LOG, SUBJECT)["deactivated"])

    def test_a_string_is_not_a_boolean(self):
        # "The JSON null value MUST NOT be used ... as it removes the typing
        # information"; a string does the same thing, so it is refused rather than
        # read as truthy.
        entries = [json.loads(json.dumps(e)) for e in ENTRIES]
        entries[2]["parameters"] = dict(entries[2].get("parameters") or {},
                                        deactivated="true")
        entries = _chain(entries)
        log = "\n".join(json.dumps(e) for e in entries) + "\n"
        with self.assertRaises(did_webvh.WebVHError) as caught:
            did_webvh.verify_log(log, SUBJECT)
        self.assertIn("JSON boolean", str(caught.exception))


class NothingComesAfterTest(unittest.TestCase):
    def test_an_update_after_the_deactivation_is_refused(self):
        # "no further updates to the DID are permitted"
        log = _log_with(3, extra_after=True)
        with self.assertRaises(did_webvh.WebVHError) as caught:
            did_webvh.verify_log(log, SUBJECT)
        self.assertIn("no longer subject to updates", str(caught.exception))


class TheWayOutObeysItTest(unittest.TestCase):
    def setUp(self):
        self.log = _log_with(3)

    def test_no_document_and_the_flag_in_resolution_metadata(self):
        result = did.resolve_with_metadata(SUBJECT, fetcher=_fetcher(self.log))
        self.assertIsNone(result.did_document)
        self.assertEqual(result.did_document_metadata, {"deactivated": True})
        self.assertNotIn("error", result.did_resolution_metadata)

    def test_resolve_refuses_rather_than_handing_back_a_document(self):
        with self.assertRaises(did.DIDError) as caught:
            did.resolve(SUBJECT, fetcher=_fetcher(self.log))
        self.assertIn("deactivated", str(caught.exception))

    def test_a_prior_version_still_resolves_and_carries_the_flag(self):
        result = did.resolve_with_metadata(SUBJECT + "?versionId=" + IDS[0],
                                           fetcher=_fetcher(self.log))
        self.assertTrue(result.ok)
        self.assertEqual(result.did_document_metadata,
                         {"versionId": result.did_document_metadata["versionId"],
                          "deactivated": True})
        self.assertEqual(result.did_document["verificationMethod"][0]["id"],
                         SUBJECT + "#key-1")

    def test_the_deactivated_version_itself_serves_no_document(self):
        verdict = did_webvh.verify_log(self.log, SUBJECT)
        last = verdict["history"][-1]["versionId"]
        result = did.resolve_with_metadata(SUBJECT + "?versionId=" + last,
                                           fetcher=_fetcher(self.log))
        self.assertIsNone(result.did_document)
        self.assertEqual(result.did_document_metadata,
                         {"versionId": last, "deactivated": True})

    def test_representation_is_refused_not_streamed(self):
        result = did.resolve_representation(SUBJECT, fetcher=_fetcher(self.log))
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "notFound")

    def test_dereference_has_no_document_to_read_from(self):
        result = did.dereference(SUBJECT + "#key-3", fetcher=_fetcher(self.log))
        self.assertEqual(result.error, "notFound")


if __name__ == "__main__":
    unittest.main()
