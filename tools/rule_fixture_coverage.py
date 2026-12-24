#!/usr/bin/env python3
"""Every normative rule we publish must have a fixture that can tell the rule from its
absence, or an explicit, reasoned entry saying it does not.

Why this exists
---------------
R6 says "a procedure ships a self-failing fixture". We shipped rules faster than fixtures:
P9, R5 and the closure fourth case got sentences first and fixtures a release later, and
nothing in the build noticed the gap. A rule without a fixture is indistinguishable from a
rule that does not hold, and no gate was measuring which was which. So the coverage itself
becomes the gate.

What green means
----------------
Green does not mean every rule has a fixture. Green means **no rule is silently ungated**:
each rule named by `docs/rule-fixtures.json` is either

  - bound to a fixture in `fixtures`, and that fixture is executed here with the arm-level
    outcome read out of its own JSON output (two arms must land on different outcomes, or
    the fixture measures nothing), or
  - listed in `gaps` with a reason and a reviewer-visible note.

Red means one of: a declared rule appears in neither list; a bound fixture fails, is
missing, or its arms agree; a gap has no reason; a draft given with --draft contains a rule
identifier the manifest does not declare.

Usage
-----
    python tools/rule_fixture_coverage.py                 # report + exit status
    python tools/rule_fixture_coverage.py --json
    python tools/rule_fixture_coverage.py --draft agent-verdict-record=<path to .txt>
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_LOCAL_MANIFEST = os.path.join(HERE, "rule-fixtures.json")
MANIFEST = _LOCAL_MANIFEST if os.path.exists(_LOCAL_MANIFEST) else os.path.join(ROOT, "docs", "rule-fixtures.json")
VERSION = "uibc-rule-fixture-coverage-v1"


def load_manifest(path=MANIFEST):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _walk(doc, path):
    cur = doc
    for step in path.split("."):
        if isinstance(cur, dict) and step in cur:
            cur = cur[step]
        else:
            return None
    return cur


def run_fixture(entry, timeout=180):
    """Run the fixture and decide from its own output whether its arms disagree."""
    # Resolve the fixture next to this file rather than through the repo layout: after a
    # `pip install`, `tools/` does not exist and only the packaged copy does.
    cmd = list(entry["command"])
    tail = cmd[-1]
    local = os.path.join(HERE, os.path.basename(tail))
    if os.path.exists(local):
        cmd[-1] = local
    argv = [sys.executable] + cmd
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run(argv, capture_output=True, text=True, cwd=ROOT,
                           timeout=timeout, env=env)
    except Exception as exc:  # noqa: BLE001 - reported, not raised
        return False, "could not run: %s" % exc, None
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-1:] or [""]
        return False, "exit %d: %s" % (r.returncode, tail[0][:160]), None
    try:
        doc = json.loads(r.stdout)
    except Exception:  # noqa: BLE001
        return False, "fixture did not print JSON", None

    spec = entry["assert"]
    rows = _walk(doc, spec["path"])
    if not isinstance(rows, list):
        return False, "no list at %s" % spec["path"], None

    if spec["kind"] == "json_case":
        picked = [c for c in rows if str(c.get(spec["match_key"], "")).startswith(spec["match_prefix"])]
        if len(picked) != 1:
            return False, "%d cases match %r" % (len(picked), spec["match_prefix"]), None
        case = picked[0]
        if not case.get("ok"):
            return False, "case %r reports ok=false" % case.get("case"), None
        outcomes = [r["outcome"] for r in case.get("rows", [])]
        distinct = sorted(set(outcomes))
        if len(distinct) < spec.get("min_distinct", 2):
            return False, "arms agree (%d distinct outcome(s): %s)" % (len(distinct), distinct), case
        return True, "%d distinct outcomes across %d arms" % (len(distinct), len(outcomes)), case

    if spec["kind"] == "json_rows":
        field = spec["field"]
        values = [r.get(field) for r in rows]
        want = spec.get("present", [])
        missing = [w for w in want if w not in values]
        if missing:
            return False, "no row with %s in %s" % (field, missing), None
        if len(set(values)) < spec.get("min_distinct", 2):
            return False, "every row reports the same %s" % field, None
        # CAP-1 (Hillier) states the bar we had not been measuring: a negative control must be
        # "refused by the rule it targets rather than by some other rule". Counting verdicts
        # alone cannot see that, so when the manifest names a reason field, the refusals must
        # also be distinguishable from one another.
        rf = spec.get("reason_field")
        if rf:
            refused = [r for r in rows if r.get(field) == spec.get("refused_value")]
            if not refused:
                return False, "no row with %s=%r to read reasons from" % (field, spec.get("refused_value")), None
            reasons = [str(r.get(rf, "")) for r in refused]
            need = spec.get("reason_min_distinct", len(refused))
            if len(set(reasons)) < need:
                return False, "%d refusal(s), only %d distinct %s (need %d): the rule cannot be told from another" % (
                    len(refused), len(set(reasons)), rf, need), None
            return True, "%d rows, %d distinct %s, %d/%d distinct refusal reasons" % (
                len(rows), len(set(values)), field, len(set(reasons)), len(refused)), None
        return True, "%d rows, %d distinct %s" % (len(rows), len(set(values)), field), None

    return False, "unknown assertion kind %r" % spec["kind"], None


# Our drafts separate a rule identifier from its title with an em dash, a colon or a comma
# depending on the document; all three are the same thing to this gate. Table-of-contents
# lines match too and collapse in the set() below.
RULE_HEADING = re.compile(r"^\s*\d+(?:\.\d+)*\.\s+([RPC]\d{1,2})\s*[—–:,]")


def headings(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = RULE_HEADING.match(line)
            if m:
                out.append(m.group(1))
    return sorted(set(out))


def build(manifest, draft_paths=None):
    fixtures = {}
    for e in manifest.get("fixtures", []):
        fixtures[e["rule"]] = e
    gaps = {}
    for g in manifest.get("gaps", []):
        gaps[g["rule"]] = g

    declared = []
    for key, sec in manifest["drafts"].items():
        for r in sec["rules"]:
            declared.append("%s:%s" % (key, r))

    rows, problems = [], []
    for rid in declared:
        if rid in fixtures:
            ok, detail, _ = run_fixture(fixtures[rid])
            rows.append({"rule": rid, "state": "fixture" if ok else "fixture-failed",
                         "detail": detail})
            if not ok:
                problems.append("%s: %s" % (rid, detail))
        elif rid in gaps:
            reason = (gaps[rid].get("reason") or "").strip()
            if not reason:
                problems.append("%s: gap entry has no reason" % rid)
                rows.append({"rule": rid, "state": "gap-no-reason", "detail": ""})
            else:
                rows.append({"rule": rid, "state": "gap", "detail": reason})
        else:
            problems.append("%s: declared but neither fixture-bound nor gap-registered" % rid)
            rows.append({"rule": rid, "state": "SILENT", "detail": ""})

    for rid in list(fixtures) + list(gaps):
        if rid not in declared:
            problems.append("%s: bound/registered but not declared by any draft" % rid)

    draft_checks = []
    for key, path in (draft_paths or {}).items():
        sec = manifest["drafts"].get(key)
        if sec is None:
            problems.append("--draft %s: unknown draft key" % key)
            continue
        if sec.get("rules_source") != "headings":
            draft_checks.append({"draft": key, "checked": False,
                                 "note": "draft carries no rule identifiers; %d rules declared by hand"
                                         % len(sec["rules"])})
            continue
        found = headings(path)
        have = sorted(set(sec["rules"]))
        extra = [r for r in found if r not in have]
        absent = [r for r in have if r not in found]
        draft_checks.append({"draft": key, "checked": True, "found": found, "declared": have})
        for r in extra:
            problems.append("%s: %s is in the text but not declared" % (key, r))
        for r in absent:
            problems.append("%s: %s is declared but not in the text" % (key, r))

    n_fix = sum(1 for r in rows if r["state"] == "fixture")
    n_gap = sum(1 for r in rows if r["state"] == "gap")
    return {
        "version": VERSION,
        "schema": "uibc-rule-fixture-coverage/v1",
        "manifest": manifest.get("schema"),
        "declared": len(declared),
        "with_fixture": n_fix,
        "with_reasoned_gap": n_gap,
        "silent": sum(1 for r in rows if r["state"] == "SILENT"),
        "rows": rows,
        "draft_checks": draft_checks,
        "problems": problems,
        "ok": not problems,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--manifest", default=MANIFEST)
    ap.add_argument("--draft", action="append", default=[], metavar="KEY=PATH",
                    help="cross-check a draft's rule headings against the manifest")
    a = ap.parse_args(argv)

    drafts = {}
    for spec in a.draft:
        if "=" not in spec:
            ap.error("--draft wants KEY=PATH")
        k, p = spec.split("=", 1)
        drafts[k] = p

    d = build(load_manifest(a.manifest), drafts)

    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("%-26s %-14s %s" % ("rule", "state", "detail"))
        for r in d["rows"]:
            print("%-26s %-14s %s" % (r["rule"], r["state"], r["detail"][:88]))
        for c in d["draft_checks"]:
            if c["checked"]:
                print("draft %-24s headings %s" % (c["draft"], ",".join(c["found"])))
            else:
                print("draft %-24s %s" % (c["draft"], c["note"]))
        print()
        print("declared %d | fixture-backed %d | reasoned gaps %d | silent %d"
              % (d["declared"], d["with_fixture"], d["with_reasoned_gap"], d["silent"]))
        for p in d["problems"]:
            print("PROBLEM", p)
        print("VERDICT:", "no rule is silently ungated" if d["ok"]
              else "%d problem(s), at least one rule is not accounted for" % len(d["problems"]))
    return 0 if d["ok"] else 1


def cli():
    """Console-script entry point: uibc-rule-coverage."""
    return main()


if __name__ == "__main__":
    sys.exit(main())
