"""Sync the shipped gate tools into the package so `pip install` users can run them.

Why this exists: the announcement said "pip install, then python tools/rule_fixture_coverage.py".
That is false after an install — `tools/` lives at the repository root, not in the wheel. The
first clean-venv test of our own sentence caught it. Rather than weaken the sentence, the
tools are now also packaged under `uibc_core/tools/` and exposed as console scripts, and the
copy is checked byte-for-byte by tests/test_packaged_tools_identity.py so the two cannot drift.

Run:  python tools/_sync_packaged_tools.py
"""
from __future__ import annotations

import hashlib
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEST = os.path.join(ROOT, "uibc_core", "tools")

FILES = [
    "rule_fixture_coverage.py",
    "verdict_record_fixtures.py",
    "point_in_time_fixtures.py",
    "scitt_comparison_fixtures.py",
    "encoding_ambiguity_fixtures.py",
    "proof_byte_form_uniqueness.py",
]
DATA = [("docs/rule-fixtures.json", "rule-fixtures.json")]


def main():
    os.makedirs(DEST, exist_ok=True)
    for name in FILES:
        src = os.path.join(HERE, name)
        dst = os.path.join(DEST, name)
        shutil.copyfile(src, dst)
        h = hashlib.sha256(open(src, "rb").read()).hexdigest()
        print("copied %-38s %s" % (name, h[:16]))
    for src_rel, dst_name in DATA:
        shutil.copyfile(os.path.join(ROOT, src_rel), os.path.join(DEST, dst_name))
        print("copied %-38s" % src_rel)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
