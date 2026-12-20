# -*- coding: utf-8 -*-
"""把 AITB strict seal 回执登记进离线库台账。

字段对齐发布前审查口径：aitb_run=run_id，aitb_receipt=run.json 绝对路径。
回执证据包在 bench/runs；本文件只登记指针、计数与清单哈希，不复制回执原件。
口径：self-run / internal，非第三方/外人实测。
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPORTS = os.path.join(BASE, "exports")
BENCH_RUNS = Path(r"D:\Workbuddy\00-总控台\bench\runs")
PRESET = "testcase-registry-offline"
SEAL_OUT = os.path.join(EXPORTS, "aitb-seal.json")
BIND = os.path.join(EXPORTS, "bind-status.json")


def latest_run():
    dirs = [d for d in BENCH_RUNS.iterdir() if d.is_dir() and PRESET in d.name]
    if not dirs:
        raise FileNotFoundError(f"找不到 preset={PRESET} 的运行目录")
    return sorted(dirs, key=lambda d: d.name)[-1]


def main():
    rdir = latest_run()
    run = json.loads((rdir / "run.json").read_text(encoding="utf-8"))
    manifest = json.loads((rdir / "manifest.json").read_text(encoding="utf-8"))

    seal = {
        "aitb_run": run["run_id"],
        "aitb_receipt": str(rdir / "run.json"),
        "receipt_dir": str(rdir),
        "preset": run["preset"],
        "title": run["title"],
        "counts": run["counts"],
        "strict": run["strict"],
        "offline": run["offline"],
        "relationship": run["relationship"],
        "evidence_class": run["evidence_class"],
        "run_by": run.get("run_by"),
        "manifest_files": manifest["files"],
        "sealed_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "self-run 内部自跑，非第三方/外人实测；仅证明本轮闸内离线备料可复跑，不代表已外发或获第三方背书。",
    }
    with open(SEAL_OUT, "w", encoding="utf-8") as f:
        json.dump(seal, f, ensure_ascii=False, indent=2)

    bind = json.load(open(BIND, encoding="utf-8"))
    bind["aitb_seal"] = {
        "aitb_run": seal["aitb_run"],
        "aitb_receipt": seal["aitb_receipt"],
        "counts": seal["counts"],
        "strict": seal["strict"],
        "evidence_class": seal["evidence_class"],
    }
    with open(BIND, "w", encoding="utf-8") as f:
        json.dump(bind, f, ensure_ascii=False, indent=2)

    print(f"aitb_run={seal['aitb_run']}")
    print(f"aitb_receipt={seal['aitb_receipt']}")
    print(f"counts={json.dumps(seal['counts'], ensure_ascii=False)} strict={seal['strict']}")


if __name__ == "__main__":
    main()
