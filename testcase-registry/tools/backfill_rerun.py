# -*- coding: utf-8 -*-
"""把本地复跑结论回填主库与绑定台账。

纪律：
- 仅回填本地 self-run 复跑结果；证据级别保持 self-run/internal，不记为外人实测。
- verdict_expect 回填探针设计预期判词；实测退出码/时间/回执指针入 evidence。
- 不改动探针命令、夹具、标准绑定与断言指纹。
"""
import json
import os
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(BASE, "cases", "local-core.jsonl")
RERUN = os.path.join(BASE, "exports", "rerun-results.json")
BIND = os.path.join(BASE, "exports", "bind-status.json")


def main():
    rerun = json.load(open(RERUN, encoding="utf-8"))
    by_id = {r["case_id"]: r for r in rerun["results"]}

    lines = []
    updated = 0
    with open(CORE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            case = json.loads(line)
            cid = case["case_id"]
            if cid in by_id:
                r = by_id[cid]
                case["verdict_expect"] = r["verdict"]
                ev = case.setdefault("evidence", {})
                ev["run_by"] = "internal-self"
                ev["receipt_ref"] = f"exports/rerun-results.json#{cid}"
                tail = (
                    f"本地复跑 {r['run_at_utc']} 实测退出码={r['actual_exit']} "
                    f"探针行为一致={r['probe_consistent']}；self-run 自跑，非第三方/外人实测。"
                )
                old_note = ev.get("note") or ""
                ev["note"] = f"{old_note} | {tail}".strip(" |")
                updated += 1
            lines.append(json.dumps(case, ensure_ascii=False))

    with open(CORE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    bind = json.load(open(BIND, encoding="utf-8"))
    pending = bind["vacant_detail"].pop("verdict-pending", [])
    bind["vacant"]["verdict-pending"] = 0
    bind["vacant"]["rerun-local"] = len(pending)
    bind["vacant_detail"]["rerun-local"] = pending
    bind["rerun_summary"] = {
        "count": len(rerun["results"]),
        "counts": rerun["meta"]["counts"],
        "evidence_class": "self-run",
        "relationship": "internal",
        "rerun_at_utc": rerun["meta"]["run_at_utc"],
        "note": "本地自跑复核；探针设计预期判词回填 verdict_expect，实测指针见 evidence.receipt_ref。",
    }
    with open(BIND, "w", encoding="utf-8") as f:
        json.dump(bind, f, ensure_ascii=False, indent=2)

    print(f"回填主库 {updated} 条；verdict-pending 转出 {len(pending)} 条到 rerun-local")


if __name__ == "__main__":
    main()
