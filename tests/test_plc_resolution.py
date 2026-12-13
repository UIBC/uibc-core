"""did:plc resolved from its published log, and one version read out of it.

Before this round `did:plc` could only be read offline: a caller had to hand the
operations in, and `uibc_core.did` did not know the method at all -- `did:plc:…`
resolved to `UnsupportedMethod`. The log *is* the identity ("each operation
referencing a prior version of the identity state by hash"), so reading it from
the directory and naming one version out of it are one job, not two.

Three things are pinned here, and each is checkable on its own:

1. the payload shapes a stranger actually gets (audit entries with a `cid`,
   and a bare list of operations) both read, and a `cid` that does not match the
   bytes is refused rather than trusted;
2. a version is named by the CID of its operation, compared as an opaque string;
3. `versionTime` is refused for this method with a reason about *this* method:
   the published operations carry no `createdAt` at all, and the times the
   directory records are audit metadata beside the signed bytes.

None of this reaches the network: `fetcher` is injected, and the payload is the
four real operations in `tests/fixtures/plc_log.json`.
"""
import json
import os
import unittest

from uibc_core import did
from uibc_core import did_plc as plc
from tests.test_plc_authority import _key, _op, _sign

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _fixture(name):
    return json.load(open(os.path.join(REPO, "tests", "fixtures", name), encoding="utf-8"))


LOG = _fixture("plc_log.json")
DID = LOG["did"]
ENTRIES = LOG["entries"]
OPERATIONS = [entry["operation"] for entry in ENTRIES]
CIDS = [entry["cid"] for entry in ENTRIES]
SERVED = _fixture("plc_document.json")


def _fetcher(payload):
    return lambda url, timeout: payload


class TheLogIsReadFromTheDirectoryTest(unittest.TestCase):
    def test_an_unversioned_plc_did_now_resolves_through_did(self):
        # Before this round: UnsupportedMethod, "no published resolution rule".
        result = did.resolve_with_metadata(DID, fetcher=_fetcher(ENTRIES))
        self.assertTrue(result.ok)
        self.assertEqual(result.did_document, SERVED)

    def test_the_audit_url_is_the_one_the_fixture_came_from(self):
        self.assertEqual(plc.audit_url(DID),
                         "https://plc.directory/%s/log/audit" % DID)
        self.assertEqual(plc.audit_url(DID, "https://example.test/"),
                         "https://example.test/%s/log/audit" % DID)

    def test_plain_https_only(self):
        with self.assertRaises(plc.PlcError):
            plc.resolve(DID, endpoint="http://plc.directory", fetcher=_fetcher(ENTRIES))

    def test_a_bare_list_of_operations_is_accepted(self):
        # No registry metadata: the CIDs are recomputed, never compared with a claim.
        result = plc.resolve(DID, fetcher=_fetcher(OPERATIONS))
        self.assertEqual(result["document"], SERVED)
        self.assertIsNone(result["published_cids"])

    def test_an_audit_cid_that_does_not_match_the_bytes_is_refused(self):
        broken = [dict(entry) for entry in ENTRIES]
        broken[2]["cid"] = "bafyreiwrongwrongwrongwrongwrongwrongwrongwrongwrongwrong"
        with self.assertRaises(plc.PlcError) as caught:
            plc.resolve(DID, fetcher=_fetcher(broken))
        self.assertIn("not the published", str(caught.exception))

    def test_a_payload_of_the_wrong_shape_is_refused_rather_than_read_generously(self):
        with self.assertRaises(plc.PlcError):
            plc.resolve(DID, fetcher=_fetcher({"nope": []}))
        with self.assertRaises(plc.PlcError):
            plc.resolve(DID, fetcher=_fetcher([]))

    def test_the_verification_is_handed_back_not_just_the_document(self):
        result = plc.resolve(DID, fetcher=_fetcher(ENTRIES))
        self.assertEqual(result["verification"]["state"], "VERIFIED")
        self.assertEqual(result["verification"]["operations"], 4)
        self.assertEqual([entry["versionId"] for entry in result["history"]], CIDS)


class AVersionsCidTest(unittest.TestCase):
    def test_the_second_version_is_not_the_final_one(self):
        result = did.resolve_with_metadata(DID + "?versionId=" + CIDS[1],
                                           fetcher=_fetcher(ENTRIES))
        self.assertTrue(result.ok)
        self.assertEqual(result.did_document_metadata, {"versionId": CIDS[1]})
        self.assertNotEqual(result.did_document, SERVED)

    def test_the_version_is_named_by_the_cid_the_log_carries(self):
        for position, cid in enumerate(CIDS):
            result = did.resolve_with_metadata(DID + "?versionId=" + cid,
                                               fetcher=_fetcher(ENTRIES))
            self.assertEqual(result.did_document_metadata["versionId"], cid, position)

    def test_an_unknown_cid_lists_the_cids_that_do_exist(self):
        result = did.resolve_with_metadata(DID + "?versionId=bafyreinope",
                                           fetcher=_fetcher(ENTRIES))
        self.assertEqual(result.error, "notFound")
        detail = result.did_resolution_metadata["uibcDetail"]
        for cid in CIDS:
            self.assertIn(cid, detail)

    def test_a_cid_prefix_is_not_a_cid(self):
        # A CID is not a number: truncating one names different bytes.
        result = did.resolve_with_metadata(DID + "?versionId=" + CIDS[1][:20],
                                           fetcher=_fetcher(ENTRIES))
        self.assertEqual(result.error, "notFound")

    def test_resolve_raises_for_a_cid_that_is_not_in_the_log(self):
        with self.assertRaises(did.VersionNotFound):
            did.resolve(DID + "?versionId=bafyreinope", fetcher=_fetcher(ENTRIES))

    def test_an_unversioned_request_keeps_the_current_document(self):
        result = did.resolve_with_metadata(DID, fetcher=_fetcher(ENTRIES))
        self.assertEqual(result.did_document, SERVED)
        self.assertNotIn("versionId", result.did_document_metadata)

    def test_representation_streams_the_selected_version(self):
        stream = did.resolve_representation(DID + "?versionId=" + CIDS[0],
                                            fetcher=_fetcher(ENTRIES))
        self.assertTrue(stream.ok)
        first = plc.document(DID, OPERATIONS[:1])["document"]
        self.assertEqual(json.loads(stream.did_document_stream), first)


class VersionTimeIsRefusedForThisMethodTest(unittest.TestCase):
    def test_a_time_selector_is_refused_with_this_method_s_reason(self):
        result = did.resolve_with_metadata(DID + "?versionTime=2026-01-01T00:00:00Z",
                                           fetcher=_fetcher(ENTRIES))
        self.assertEqual(result.error, "notFound")
        detail = result.did_resolution_metadata["uibcDetail"]
        self.assertIn("no time in its signed bytes", detail)
        self.assertIn("plc", detail)

    def test_a_history_entry_without_a_time_cannot_satisfy_a_time_selector(self):
        # The guard under the refusal: even if a caller reaches select_version directly
        # with plc's history, "no time recorded" is not "a time".
        history = [{"versionId": "bafyrei1", "versionTime": None, "state": None}]
        with self.assertRaises(did.VersionNotFound):
            did.select_version(history, version_time="2026-01-01T00:00:00Z")

    def test_two_selectors_are_still_refused(self):
        result = did.resolve_with_metadata(
            DID + "?versionId=%s&versionTime=2026-01-01T00:00:00Z" % CIDS[0],
            fetcher=_fetcher(ENTRIES))
        self.assertEqual(result.error, "notFound")
        self.assertIn("no rule for combining", result.did_resolution_metadata["uibcDetail"])


class TheTombstoneVersionTest(unittest.TestCase):
    """A tombstone clears the data and retires the DID, so it has no document."""

    def _log_with_tombstone(self):
        key, private = _key()
        genesis = _sign(_op([key]), private)
        did_name = plc.identifier_from_operation(genesis)  # this is the whole DID
        tomb = {"type": "plc_tombstone", "prev": plc.operation_cid(genesis)}
        _sign(tomb, private)
        return did_name, [genesis, tomb]

    def test_the_tombstone_version_has_no_document(self):
        did_name, operations = self._log_with_tombstone()
        with self.assertRaises(plc.PlcError) as caught:
            plc.document_for_version(did_name, operations,
                                     plc.operation_cid(operations[-1]))
        self.assertIn("tombstone", str(caught.exception))

    def test_the_version_before_the_tombstone_still_has_one(self):
        did_name, operations = self._log_with_tombstone()
        rendered = plc.document_for_version(did_name, operations,
                                            plc.operation_cid(operations[0]))
        self.assertEqual(rendered["document"]["id"], did_name)
        self.assertEqual(rendered["position"], 0)

    def test_a_retired_did_does_not_resolve_to_a_current_document(self):
        did_name, operations = self._log_with_tombstone()
        result = did.resolve_with_metadata(did_name, fetcher=_fetcher(operations))
        self.assertEqual(result.error, "notFound")
        self.assertIn("tombstone", result.did_resolution_metadata["uibcDetail"])


if __name__ == "__main__":
    unittest.main()
