"""Packaged copies of the shipped gate tools, runnable after `pip install`.

The files in this directory are byte-for-byte copies produced by
`python tools/_sync_packaged_tools.py`; `tests/test_packaged_tools_identity.py` fails if they
drift. Each console script below execs its copy rather than re-implementing it, so an
installed user runs the same bytes the repository ships.
"""
from __future__ import annotations

import os
import runpy
import sys


def _run(filename):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    sys.argv = [path] + sys.argv[1:]
    runpy.run_path(path, run_name="__main__")


def coverage():
    """uibc-rule-coverage: is every published rule fixture-backed or an accounted gap?"""
    _run("rule_fixture_coverage.py")


def verdict_record():
    """uibc-fixtures-verdict: R1-R5, R7, R8 arm-level fixtures."""
    _run("verdict_record_fixtures.py")


def point_in_time():
    """uibc-fixtures-pit: P1-P8 arm-level fixtures."""
    _run("point_in_time_fixtures.py")


def scitt_comparison():
    """uibc-fixtures-scitt: R1-R4 arm-level fixtures."""
    _run("scitt_comparison_fixtures.py")


def encoding_ambiguity():
    """uibc-fixtures-encoding: P9, R5, closure, closure with several accepted encodings."""
    _run("encoding_ambiguity_fixtures.py")


def proof_byte_form():
    """uibc-fixtures-byte-form: one commitment admits one proof encoding."""
    _run("proof_byte_form_uniqueness.py")
