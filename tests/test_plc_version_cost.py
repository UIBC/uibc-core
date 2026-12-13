"""One verification of a did:plc log, however many versions are asked for.

Round 97 shipped `document_for_version` by rendering the *prefix* through
`document()`, which verifies the prefix again. So one version selection verified
the log twice: once for the version, once more for the prefix. That is a factor of
two in signature work per request, and it grows with the log's length rather than
staying put.

What this pins is a count, not a stopwatch: how many signatures are verified to
answer one question. A smaller number with the same answer is the whole claim.

A "pass" here is one walk of the whole log, i.e. one call to `verify_log`: that
is the unit whose count the fix halves, and counting signature checks instead
would count the ranking attempts inside a single walk as well. Nothing here asserts a wall-clock time -- a number that
would say more about the machine than about the code.
"""
import json
import os
import unittest
from unittest import mock

from uibc_core import did
from uibc_core import did_plc as plc
from tests.test_plc_authority import _key, _op, _sign

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = json.load(open(os.path.join(REPO, "tests", "fixtures", "plc_log.json"),
                     encoding="utf-8"))
DID = LOG["did"]
OPERATIONS = [entry["operation"] for entry in LOG["entries"]]
CIDS = [entry["cid"] for entry in LOG["entries"]]


class Counter:
    """Calls the real check and counts the calls."""

    def __init__(self):
        self.count = 0
        self._real = plc.verify_log

    def __call__(self, *args, **kwargs):
        self.count += 1
        return self._real(*args, **kwargs)


def _counted(call):
    counter = Counter()
    with mock.patch.object(plc, "verify_log", counter):
        result = call()
    return result, counter.count


def _long_log(updates=5):
    """A genesis plus `updates` rotations, minted locally: a log long enough that
    a second walk would be visible in the count."""
    key, private = _key()
    operations = [_sign(_op([key], also=["at://a.example.com"]), private)]
    for step in range(updates):
        next_key, next_private = _key()
        operations.append(_sign(
            _op([next_key], prev=plc.operation_cid(operations[-1]),
                also=["at://a%d.example.com" % step]),
            private))
        key, private = next_key, next_private
    return plc.identifier_from_operation(operations[0]), operations


class OneFassForOneQuestionTest(unittest.TestCase):
    def test_a_version_of_the_public_log_costs_one_pass(self):
        # One version asked for, one walk of the log -- not one walk per version.
        rendered, checks = _counted(
            lambda: plc.document_for_version(DID, OPERATIONS, CIDS[2]))
        self.assertEqual(rendered["document"]["id"], DID)
        self.assertEqual(checks, 1)

    def test_the_count_does_not_depend_on_which_version_is_asked_for(self):
        for position, cid in enumerate(CIDS):
            _, checks = _counted(
                lambda cid=cid: plc.document_for_version(DID, OPERATIONS, cid))
            self.assertEqual(checks, 1, position)

    def test_a_longer_log_still_costs_one_walk(self):
        did_name, operations = _long_log(5)
        self.assertEqual(len(operations), 6)
        _, checks = _counted(lambda: plc.document_for_version(
            did_name, operations, plc.operation_cid(operations[3]))
        )
        self.assertEqual(checks, 1)

    def test_through_the_resolver_it_is_still_one_pass(self):
        # The path a caller actually takes: resolve with a versionId. `did.py` hands
        # the verdict it already has to `document_for_version`, so the log is verified
        # once, not twice.
        _, checks = _counted(lambda: did.resolve_with_metadata(
            DID + "?versionId=" + CIDS[1],
            fetcher=lambda url, timeout: LOG["entries"])
        )
        self.assertEqual(checks, 1)


class TheAnswerDidNotChangeTest(unittest.TestCase):
    def test_the_version_document_is_the_one_the_prefix_renders(self):
        # The economy is only legitimate if the output is identical to the slow way:
        # verify the prefix on its own, render it, and compare.
        for position, cid in enumerate(CIDS):
            economical = plc.document_for_version(DID, OPERATIONS, cid)
            slow = plc.document(DID, OPERATIONS[:position + 1])
            self.assertEqual(economical["document"], slow["document"], position)

    def test_the_last_version_is_the_current_document(self):
        economical = plc.document_for_version(DID, OPERATIONS, CIDS[-1])
        self.assertEqual(economical["document"], plc.document(DID, OPERATIONS)["document"])

    def test_a_stale_verdict_is_not_trusted_when_it_disagrees(self):
        # A caller that hands a verdict saying INVALID gets the refusal, not a
        # document: the shortcut skips the work, not the judgement.
        broken = plc.verify_log(DID, OPERATIONS[:2])
        bad = dict(broken, state="INVALID", detail="handed in by a caller")
        with self.assertRaises(plc.PlcError):
            plc.document_for_version(DID, OPERATIONS, CIDS[2], verdict=bad)


if __name__ == "__main__":
    unittest.main()
