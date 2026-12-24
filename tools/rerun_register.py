"""Register who actually ran what, and refuse to let a self-run wear a stranger's clothes.

Why this file exists
--------------------
2026-12-24: seventeen letters went out citing numbers. Most of those numbers came from
runs we did ourselves, following the public path (PyPI sdist, anonymous tarball, the
counterpart's own tree). That is worth something - it is what a stranger would do - but
it is not a third party, and the difference is the whole point of an evidence level.
The mnemonic already in use elsewhere: E1/E2 own corpus, E3 stranger-path run by us,
E4 run by someone with no relationship to us.

The rule this enforces, mechanically:
  - every entry names a level and a runner;
  - level E4 requires the runner's domain to be outside ours AND a message id or URL
    that is not ours - a third party you cannot point at does not exist;
  - level E3 must say in words that the runner is us, because "as an outsider would"
    is a method, not an author;
  - level E1/E2 may not be quoted in outbound material as if they were E3/E4
    (checked by `--outbound`, which refuses E1/E2-only citations).

Usage:
    python tools/rerun_register.py --check            # validate
    python tools/rerun_register.py --emit-md          # regenerate docs/RERUN-REGISTER.md
    python tools/rerun_register.py --check --outbound # stricter: what may be cited outward
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
REG = os.path.join(REPO, "docs", "rerun-register.json")
MD = os.path.join(REPO, "docs", "RERUN-REGISTER.md")
OUR_DOMAINS = ("126.com", "synomos.ai", "lgd-lab", "uibc")
LEVELS = {"E1": "own corpus, our fixtures", "E2": "own tooling on own artefacts",
          "E3": "stranger path, our hands", "E4": "third party, no relationship"}


def load():
    with open(REG, encoding="utf-8") as fh:
        return json.load(fh)


def check(doc, outbound=False):
    problems = []
    for e in doc["entries"]:
        eid = e.get("id", "<no id>")
        for key in ("id", "what", "level", "runner", "ran_at", "result", "evidence"):
            if not e.get(key):
                problems.append("%s: missing %s" % (eid, key))
        lvl = e.get("level")
        if lvl not in LEVELS:
            problems.append("%s: level %r not in %s" % (eid, lvl, ", ".join(LEVELS)))
            continue
        runner = (e.get("runner") or "").lower()
        if lvl == "E4":
            if any(d in runner or d in json.dumps(e.get("evidence"), ensure_ascii=False).lower()
                   for d in OUR_DOMAINS):
                problems.append("%s: E4 but the runner or evidence points back at us" % eid)
            if not e.get("their_message_id") and not e.get("their_url"):
                problems.append("%s: E4 requires their_message_id or their_url" % eid)
        if lvl == "E3":
            note = (e.get("who_ran_it") or "").lower()
            if "us" not in note and "ours" not in note and "self" not in note:
                problems.append("%s: E3 must state in who_ran_it that the runner is us" % eid)
        if outbound and lvl in ("E1", "E2") and e.get("cited_outward"):
            # Citing an own-corpus result outward is allowed; citing it as if someone else
            # ran it is not. So the test is on the wording, not on the citation: an E1/E2
            # entry that travels must say whose hands did the work.
            wording = (e.get("outward_wording") or "").lower()
            # Word boundaries, not substrings: "confirmed" contains "me", so a substring
            # test passes an outbound sentence that never says who ran it. Measured
            # 2026-12-24 - the hostile entry went green until this was tightened.
            if not re.search(r"\b(our|ours|us|me|we|my)\b", wording) and not any(
                    k in wording for k in ("我方", "自跑", "我们")):
                problems.append("%s: cited outward at level %s without saying in outward_wording "
                                "that the runner is us - that is a self-run wearing a stranger's "
                                "clothes" % (eid, lvl))
    return problems


def _promo_lines(doc):
    out = ["", "## 升到 E4 的路线（每条自跑都写清谁能把它变成第三方结果）", ""]
    for e in doc["entries"]:
        if e.get("promotion_to_E4"):
            out.append("- **%s**（现 %s）→ %s" % (e["id"], e["level"], e["promotion_to_E4"]))
    return out


def to_md(doc):
    lines = ["# 复跑登记（RERUN-REGISTER）", "",
             doc.get("discipline", ""), "",
             "| id | 级别 | 谁跑的 | 跑的是什么 | 结果 | 证据 |",
             "|---|---|---|---|---|---|"]
    for e in doc["entries"]:
        lines.append("| `%s` | **%s** | %s | %s | %s | %s |" % (
            e["id"], e["level"], e.get("who_ran_it") or e["runner"], e["what"],
            e["result"], ", ".join(e["evidence"]) if isinstance(e["evidence"], list) else e["evidence"]))
    lines += ["", "## 级别含义", ""]
    for k, v in LEVELS.items():
        lines.append("- **%s** — %s" % (k, v))
    lines += ["", "## 禁止写法", "",
              "- 不得把 E3 写成“外人实测”“第三方复跑”“独立验证”；正确写法是“按外人路径自跑（runner 为我方）”。",
              "- 不得在对外材料里单独引用 E1/E2 作为“可被他人复现”的证据；它们只证明我们自己能跑通。",
              "- E4 必须有可点的对方 message id 或 URL；没有出处的“第三方说”一律不写。", ""]
    lines += _promo_lines(doc)
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--outbound", action="store_true")
    ap.add_argument("--emit-md", action="store_true")
    a = ap.parse_args()
    doc = load()
    if a.emit_md:
        with open(MD, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(to_md(doc))
        print("wrote", os.path.relpath(MD, REPO))
    if a.check:
        problems = check(doc, outbound=a.outbound)
        for p in problems:
            print("PROBLEM", p)
        n = len(doc["entries"])
        by = {}
        for e in doc["entries"]:
            by[e["level"]] = by.get(e["level"], 0) + 1
        print("entries %d | %s | problems %d" % (
            n, " ".join("%s=%d" % kv for kv in sorted(by.items())), len(problems)))
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
