"""The coverage gate has to be able to go red, and it has to go red for the right reasons.

Each test below is a way a rule could slip through ungated, or a way a fixture could pass
while measuring nothing. If any of them came back green the gate would be decoration.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOOL = os.path.join(ROOT, "tools", "rule_fixture_coverage.py")
MANIFEST = os.path.join(ROOT, "docs", "rule-fixtures.json")


def run(manifest, drafts=(), extra=()):
    argv = [sys.executable, TOOL, "--manifest", manifest, "--json"]
    for k, p in drafts:
        argv += ["--draft", "%s=%s" % (k, p)]
    argv += list(extra)
    r = subprocess.run(argv, capture_output=True, text=True, cwd=ROOT, timeout=300)
    return r.returncode, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else {})


def edited(tmp_path, mutate):
    d = json.load(open(MANIFEST, encoding="utf-8"))
    mutate(d)
    p = os.path.join(str(tmp_path), "m.json")
    open(p, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False))
    return p


def test_shipped_manifest_is_green():
    code, d = run(MANIFEST)
    assert code == 0, d.get("problems")
    assert d["silent"] == 0
    assert d["declared"] == d["with_fixture"] + d["with_reasoned_gap"]
    assert d["with_fixture"] >= 1 and d["with_reasoned_gap"] >= 1


def test_a_rule_with_neither_fixture_nor_gap_is_red(tmp_path):
    def m(d):
        d["drafts"]["agent-verdict-record"]["rules"].append("R10")
    code, d = run(edited(tmp_path, m))
    assert code == 1
    assert any("R10" in p and "neither" in p for p in d["problems"]), d["problems"]
    assert [r for r in d["rows"] if r["rule"].endswith("R10")][0]["state"] == "SILENT"


def test_a_gap_without_a_reason_is_red(tmp_path):
    def m(d):
        d["gaps"][0]["reason"] = "  "
    code, d = run(edited(tmp_path, m))
    assert code == 1
    assert any("no reason" in p for p in d["problems"]), d["problems"]


def test_a_fixture_whose_arms_agree_is_red(tmp_path):
    fake = os.path.join(str(tmp_path), "agree.py")
    open(fake, "w", encoding="utf-8").write(
        "import json\n"
        "print(json.dumps({'results': [{'case': 'P9 x', 'ok': True, 'rows': "
        "[{'arm': 'conforming', 'outcome': 'same'}, {'arm': 'variant', 'outcome': 'same'}]}]}))\n"
    )

    def m(d):
        d["fixtures"] = [e for e in d["fixtures"] if e["rule"] == "point-in-time-verdicts:P9"]
        d["fixtures"][0]["command"] = [fake]
    code, d = run(edited(tmp_path, m))
    assert code == 1
    assert any("arms agree" in p for p in d["problems"]), d["problems"]


def test_a_bound_rule_that_no_draft_declares_is_red(tmp_path):
    def m(d):
        d["gaps"] = [g for g in d["gaps"] if g["rule"] != "lifecycle-closure:C4"]
        d["fixtures"].append({"rule": "lifecycle-closure:C4", "why": "phantom",
                              "command": d["fixtures"][0]["command"],
                              "assert": d["fixtures"][0]["assert"]})
        for k in d["drafts"]:
            d["drafts"][k]["rules"] = [r for r in d["drafts"][k]["rules"] if r != "C4"]
    code, d = run(edited(tmp_path, m))
    assert code == 1
    assert any("not declared" in p for p in d["problems"]), d["problems"]


def test_draft_crosscheck_catches_an_undeclared_rule(tmp_path):
    draft = os.path.join(str(tmp_path), "d.txt")
    open(draft, "w", encoding="utf-8").write(
        "4.1.  R1 — one\n4.2.  R2 — two\n4.3.  R5 — five\n4.10. R10 — ten\n")
    code, d = run(MANIFEST, drafts=[("agent-verdict-record", draft)])
    assert code == 1
    assert any("R10 is in the text but not declared" in p for p in d["problems"]), d["problems"]

def test_collapsing_the_refusal_reasons_is_red(tmp_path):
    """CAP-1's bar: a refusal must come from the rule it targets, not from another. Four
    refusals sharing one sentence cannot show that, so the gate must refuse to call it covered."""
    fake = os.path.join(str(tmp_path), "same_reason.py")
    open(fake, "w", encoding="utf-8").write(
        "import json\n"
        "print(json.dumps({'rows': [\n"
        "  {'verdict': 'ACCEPT', 'reason': 'verifies'},\n"
        "  {'verdict': 'REJECT', 'reason': 'not canonical'},\n"
        "  {'verdict': 'REJECT', 'reason': 'not canonical'},\n"
        "  {'verdict': 'REJECT', 'reason': 'not canonical'},\n"
        "  {'verdict': 'REJECT', 'reason': 'not canonical'}]}))\n"
    )

    def m(d):
        d["fixtures"] = [e for e in d["fixtures"] if e["rule"] == "agent-verdict-record:R9"]
        d["fixtures"][0]["command"] = [fake]
    code, d = run(edited(tmp_path, m))
    assert code == 1
    assert any("distinct reason" in p for p in d["problems"]), d["problems"]
