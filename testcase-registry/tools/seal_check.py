# -*- coding: utf-8 -*-
"""用例库 AITB seal 自检判据脚本（判据在代码，不在 preset）。

核对项（全部现读，不手编计数）：
- 主库用例在位、指纹非空；
- 本地复跑回执与主库逐条对应，探针行为全部一致，无 INCONCLUSIVE；
- 一致性总检 error_count == 0；
- 关键离线产物在位且非空。

退出码：0 = PASS，1 = 未过。口径：self-run 自跑，非第三方/外人实测。
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPORTS = os.path.join(BASE, "exports")

REQUIRED_FILES = [
    "registry.json",
    "cases.csv",
    "rerun-results.json",
    "bind-status.json",
    "consistency-audit.json",
    "aitb-seal.json",
]


def load_jsonl(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def main():
    problems = []

    # 1. 主库
    cases = load_jsonl(os.path.join(BASE, "cases", "local-core.jsonl"))
    case_ids = {c["case_id"] for c in cases}
    if not cases:
        problems.append("主库为空")
    for c in cases:
        if not c.get("fingerprint"):
            problems.append(f"空指纹: {c['case_id']}")

    # 2. 复跑回执
    rerun = json.load(open(os.path.join(EXPORTS, "rerun-results.json"), encoding="utf-8"))
    results = rerun["results"]
    by_id = {r["case_id"]: r for r in results}
    counts = {"PASS": 0, "FAIL": 0, "INCONCLUSIVE": 0}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
        if not r["probe_consistent"]:
            problems.append(f"探针行为不一致: {r['case_id']}")
        if r["verdict"] == "INCONCLUSIVE":
            problems.append(f"存在存疑判词: {r['case_id']}")
    # 回执逐条对回主库
    for c in cases:
        ev = c.get("evidence", {})
        ref = ev.get("receipt_ref") or ""
        if "#" in ref:
            rid = ref.split("#", 1)[1]
            if rid not in by_id:
                problems.append(f"回执指针悬空: {c['case_id']} -> {rid}")

    # 3. 一致性总检
    audit = json.load(open(os.path.join(EXPORTS, "consistency-audit.json"), encoding="utf-8"))
    if audit["meta"]["error_count"] != 0:
        problems.append(f"总检未清零: errors={audit['meta']['error_count']}")

    # 4. 产物在位
    for name in REQUIRED_FILES:
        p = os.path.join(EXPORTS, name)
        if not os.path.isfile(p) or os.path.getsize(p) == 0:
            problems.append(f"产物缺失或为空: {name}")
    manifest = os.path.join(BASE, "MANIFEST.sha256")
    if not os.path.isfile(manifest) or os.path.getsize(manifest) == 0:
        problems.append("MANIFEST.sha256 缺失或为空")

    if problems:
        print("SEAL-CHECK: FAIL")
        for p in problems:
            print("  -", p)
        return 1

    print(
        f"SEAL-CHECK: PASS cases={len(cases)} rerun={len(results)} "
        f"PASS={counts['PASS']} FAIL={counts['FAIL']} INCONCLUSIVE={counts['INCONCLUSIVE']} "
        f"errors={audit['meta']['error_count']} warnings={audit['meta']['warning_count']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
