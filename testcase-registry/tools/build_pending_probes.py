# -*- coding: utf-8 -*-
"""
待复跑探针清单生成（闸内离线备料）
提取主库 verdict-pending 探针的命令、预期、夹具、标准绑定与目标文件存在性，
生成可复跑清单 exports/pending-probes.json。
纪律：只整理清单，不实际运行探针、不凑判词、不回填 verdict_expect；utf-8 显式编码。
"""
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(BASE, "cases", "local-core.jsonl")
BIND = os.path.join(BASE, "exports", "bind-status.json")
UIBCC = r"D:\Workbuddy\uibc-core-clean"
OUT = os.path.join(BASE, "exports", "pending-probes.json")

TARGET_RE = re.compile(r"(?:tools|tests)/[A-Za-z0-9_]+\.py")


def load_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    cases = load_jsonl(CASES)
    pending = set()
    if os.path.exists(BIND):
        bd = json.load(open(BIND, "r", encoding="utf-8"))
        pending = set(bd.get("vacant_detail", {}).get("verdict-pending", []))

    items = []
    file_exists = 0
    for c in cases:
        cid = c["case_id"]
        if cid not in pending:
            continue
        probe = c.get("probe") or {}
        cmd = probe.get("cmd", "")
        targets = sorted(set(TARGET_RE.findall(cmd)))
        exists = [os.path.exists(os.path.join(UIBCC, t)) for t in targets]
        all_exist = all(exists) if targets else False
        if all_exist:
            file_exists += 1
        items.append({
            "case_id": cid,
            "title": c.get("title"),
            "source": c.get("source"),
            "std_id": c.get("links", {}).get("std_id"),
            "assertion_type": c.get("assertion_type"),
            "lgd_t": c.get("lgd_t", []),
            "probe": {
                "cmd": cmd,
                "expect": probe.get("expect"),
            },
            "fixture_ref": c.get("fixture_ref"),
            "target_files": targets,
            "target_files_exist": all_exist,
            "run_status": "pending",
            "note": "待门禁开放后在 uibc-core-clean 工作目录复跑；当前未运行、未回填判词。",
        })

    out = {
        "meta": {
            "pending_total": len(items),
            "target_files_exist": file_exists,
            "workdir": UIBCC,
            "note": "清单为离线整理；复跑结论须按证据纪律记录，self-run 不得记为外人实测。",
        },
        "probes": items,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: 待复跑探针清单 %d 条，目标文件齐备 %d 条" % (len(items), file_exists))


if __name__ == "__main__":
    main()
