"""Replay fixtures/rec734 against the recommendation-record contract.

Pins the four failure modes from AssetOpsBench issue #734:
stale evidence, a check that did not run, a check that ran and failed, and an
append-only human correction; plus the scope-drop negative control.

These are bundled self-run fixtures. A green test here is a two-implementation
cross-check inside CI, not an outside reproduction, and no verdict in this
bundle is operational readiness.
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import rec734_check as checker  # noqa: E402

BUNDLE = os.path.join(ROOT, "fixtures", "rec734")


def _load(name):
    with open(os.path.join(BUNDLE, name), encoding="utf-8") as fh:
        return json.load(fh)


class TestRec734Registry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(BUNDLE, "expected.json"), encoding="utf-8") as fh:
            cls.registry = json.load(fh)["cases"]

    def test_every_record_matches_expected_verdict(self):
        for case, meta in self.registry.items():
            rec = _load(meta["file"])
            out = checker.judge(rec)
            expected = meta["expected"]
            self.assertEqual(out["decision"], expected["decision"], case)
            self.assertEqual(out["general_approval"], expected["general_approval"], case)
            self.assertEqual(out["flags"], sorted(expected.get("flags", [])), case)

    def test_stale_evidence_holds_and_does_not_proceed(self):
        out = checker.judge(_load("stale-evidence.json"))
        self.assertEqual(out["decision"], "HOLD")
        self.assertIn("stale_evidence", out["flags"])
        self.assertFalse(out["general_approval"])

    def test_not_run_is_distinct_from_failed(self):
        not_run = checker.judge(_load("check-not-run.json"))
        failed = checker.judge(_load("check-failed.json"))
        self.assertEqual(not_run["decision"], "INCONCLUSIVE")
        self.assertIn("check_not_run", not_run["flags"])
        self.assertEqual(failed["decision"], "REFUSE")
        self.assertIn("check_failed", failed["flags"])
        self.assertNotEqual(not_run["flags"], failed["flags"])

    def test_append_only_correction_resolves_to_original(self):
        original = _load("human-correction-original.json")
        v2 = _load("human-correction-v2.json")
        self.assertEqual(v2["correction"]["correction_of"], original["record_id"])
        again = checker.judge(original)
        self.assertEqual(again["digest"], checker.computed_digest(original))
        self.assertEqual(checker.judge(v2)["decision"], "INCONCLUSIVE")

    def test_scope_drop_negative_control_is_refused(self):
        out = checker.judge(_load("negative-control-scope-drop.json"))
        self.assertIn("scope_drop", out["flags"])
        self.assertIn("general_approval_overclaim", out["flags"])
        self.assertIn("narrow_check_read_as_general", out["flags"])
        self.assertFalse(out["general_approval"])

    def test_same_bytes_replay_to_same_digest(self):
        rec = _load("clean-proceed.json")
        first = checker.judge(rec)
        second = checker.judge(rec)
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(first["decision"], second["decision"])

    def test_malformed_record_is_error_not_a_pass(self):
        broken = {"format": "other", "record_id": "x"}
        out = checker.judge(broken)
        self.assertEqual(out["decision"], "ERROR")
        self.assertIn("malformed", out["flags"])


if __name__ == "__main__":
    unittest.main()
