"""The packaged copies of the gate tools must be the same bytes as the repository ones.

They exist because `pip install` has no `tools/` directory: our own announcement said
"pip install, then python tools/rule_fixture_coverage.py", which was false for an installed
package. Shipping a second copy fixes that and creates the classic second-copy risk — this
test is what keeps it from becoming two specifications.
"""
import hashlib
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = os.path.join(ROOT, "tools")
DST = os.path.join(ROOT, "uibc_core", "tools")

FILES = ["rule_fixture_coverage.py", "verdict_record_fixtures.py", "point_in_time_fixtures.py",
         "scitt_comparison_fixtures.py", "encoding_ambiguity_fixtures.py",
         "proof_byte_form_uniqueness.py"]


def _sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def test_packaged_copies_are_identical():
    for name in FILES:
        a, b = os.path.join(SRC, name), os.path.join(DST, name)
        assert os.path.exists(b), "%s is not packaged; run tools/_sync_packaged_tools.py" % name
        assert _sha(a) == _sha(b), "%s drifted from its packaged copy" % name


def test_packaged_manifest_matches_docs_manifest():
    a = os.path.join(ROOT, "docs", "rule-fixtures.json")
    b = os.path.join(DST, "rule-fixtures.json")
    assert os.path.exists(b), "packaged rule-fixtures.json missing"
    assert _sha(a) == _sha(b), "packaged ledger drifted from docs/rule-fixtures.json"


def test_console_scripts_are_declared():
    toml = open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8").read()
    for script in ("uibc-rule-coverage", "uibc-fixtures-verdict", "uibc-fixtures-pit",
                   "uibc-fixtures-scitt", "uibc-fixtures-encoding", "uibc-fixtures-byte-form"):
        assert script in toml, script
