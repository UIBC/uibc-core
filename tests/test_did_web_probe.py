"""The receipt from a real did:web run, checked without a network connection.

`tests/` resolves did:web through an injected fetcher everywhere else, so the
transport -- the code that reads a socket -- had never been run against bytes a
host actually sent. `tools/did_web_probe.py --run` closes that gap and leaves a
receipt; these tests read the receipt and refuse to let it drift into a claim it
cannot support. They do not fetch anything.
"""
import json
import os
import re
import unittest

from uibc_core import did as didmod

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECEIPT = os.path.join(ROOT, "docs", "DID-WEB-PROBE.json")


def _receipt():
    with open(RECEIPT, encoding="utf-8") as handle:
        return json.load(handle)


class ReceiptShapeTest(unittest.TestCase):
    def test_the_receipt_says_when_and_by_whom(self):
        receipt = _receipt()
        self.assertRegex(receipt["checked_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertIn("not a third-party attestation", receipt["operator"])

    def test_every_probe_recorded_the_whole_form(self):
        for record in _receipt()["probes"]:
            with self.subTest(did=record.get("did")):
                for field in ("did", "status", "transport", "resolve", "expected",
                              "holds"):
                    self.assertIn(field, record)
                self.assertTrue(record["did"].startswith("did:web:"))

    def test_a_digest_is_a_sha256_whenever_bytes_were_measured(self):
        for record in _receipt()["probes"]:
            if record.get("bytes") is None:
                continue
            with self.subTest(did=record["did"]):
                self.assertRegex(record["sha256"], r"^[0-9a-f]{64}$")
                self.assertGreater(record["bytes"], 0)


class ReceiptVerdictTest(unittest.TestCase):
    def test_every_verdict_is_one_this_build_can_emit(self):
        allowed = set(didmod.DID_RESOLUTION_ERRORS) | {"resolved", "raised"}
        for record in _receipt()["probes"]:
            with self.subTest(did=record["did"]):
                self.assertIn(record["resolve"], allowed)

    def test_no_expectation_is_recorded_as_unmet(self):
        # A probe that records whatever it saw has no reading. If one of these
        # hosts changes shape, this fails and the receipt has to be re-run.
        for record in _receipt()["probes"]:
            with self.subTest(did=record["did"]):
                self.assertTrue(record["holds"],
                                "%s: expected %r, got %r" % (record["did"],
                                                             record["expected"],
                                                             record["resolve"]))

    def test_the_resolved_documents_arrived_as_document_media_types(self):
        resolved = [r for r in _receipt()["probes"] if r["resolve"] == "resolved"]
        self.assertTrue(resolved, "no did:web document was actually resolved")
        for record in resolved:
            with self.subTest(did=record["did"]):
                base = record["content_type"].split(";")[0].strip().lower()
                self.assertIn(base, didmod.DOCUMENT_CONTENT_TYPES)
                self.assertEqual(record["document_id"], record["did"])

    def test_the_soft_404_is_recorded_as_a_refusal_not_as_json(self):
        # 200, text/html, a web page: the case that used to be reported as "not JSON".
        soft = [r for r in _receipt()["probes"]
                if r["status"] == 200 and "html" in (r["content_type"] or "")]
        self.assertTrue(soft, "the receipt lost the 200-with-a-web-page case")
        for record in soft:
            with self.subTest(did=record["did"]):
                self.assertEqual(record["resolve"], "raised")
                self.assertIn("not a DID document media type", record["transport"])

    def test_a_404_is_not_found_and_carries_what_arrived(self):
        missing = [r for r in _receipt()["probes"] if r["status"] == 404]
        self.assertTrue(missing)
        for record in missing:
            with self.subTest(did=record["did"]):
                self.assertEqual(record["resolve"], "notFound")
                self.assertIn("did not", record["transport"].replace("and not with", "did not"))

    def test_the_receipt_never_claims_a_good_document(self):
        text = json.dumps(_receipt())
        for claim in ("verified", "valid document", "signature checked"):
            self.assertNotIn(claim, text)


class ProbeToolCheckTest(unittest.TestCase):
    def test_the_offline_check_passes_on_the_stored_receipt(self):
        import importlib.util
        path = os.path.join(ROOT, "tools", "did_web_probe.py")
        spec = importlib.util.spec_from_file_location("did_web_probe", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.check(), 0)

    def test_no_third_party_claim_in_the_markdown_either(self):
        md = os.path.join(ROOT, "docs", "DID-WEB-PROBE.md")
        with open(md, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("not a third-party attestation", text)
        self.assertIsNone(re.search(r"(?i)verified by|attested by", text))


if __name__ == "__main__":
    unittest.main()
