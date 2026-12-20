# -*- coding: utf-8 -*-
"""
标准族可达性缺口盘点（闸内只读备料）
只统计现状与分层优先级，不 fetch 远端、不改 reachability 状态、不回填版本/哈希。
分层：
  internal      内部仓代码件，按内部件核验，不走外部一手标准 fetch
  p1_url_ready  已有外部规范链接，可优先一手 fetch 坐实版本/日期/哈希
  p2_no_url     无规范直达链接，需先定位原文链接再坐实
纪律：utf-8 显式编码；闸内离线，不触达远端。
"""
import json
import os
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STDS = os.path.join(BASE, "standards", "standards.jsonl")
OUT = os.path.join(BASE, "exports", "standards-coverage.json")


def load_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    rows = load_jsonl(STDS)
    tiers = {"internal": [], "p1_url_ready": [], "p2_no_url": []}
    field_gap = {"url": 0, "version": 0, "source_date": 0, "source_sha256": 0}

    for r in rows:
        has_url = bool(r.get("url"))
        has_version = bool(r.get("version"))
        has_date = bool(r.get("source_date"))
        has_sha = bool(r.get("source_sha256"))
        field_gap["url"] += not has_url
        field_gap["version"] += not has_version
        field_gap["source_date"] += not has_date
        field_gap["source_sha256"] += not has_sha

        if r.get("org") == "INTERNAL":
            tier = "internal"
        elif has_url:
            tier = "p1_url_ready"
        else:
            tier = "p2_no_url"

        gaps = [k for k, ok in (("url", has_url), ("version", has_version),
                                ("source_date", has_date), ("source_sha256", has_sha))
                if not ok]
        tiers[tier].append({
            "std_id": r["std_id"],
            "org": r["org"],
            "title": r["title"],
            "url": r.get("url"),
            "version": r.get("version"),
            "source_date": r.get("source_date"),
            "source_sha256": r.get("source_sha256"),
            "reachability": r.get("reachability"),
            "clause_count": r.get("clause_count"),
            "linked_cases": r.get("linked_cases", []),
            "gap_tags": gaps,
        })

    out = {
        "meta": {
            "total": len(rows),
            "tier_counts": {k: len(v) for k, v in tiers.items()},
            "field_gap": field_gap,
            "reachability_counts": dict(Counter(r.get("reachability") for r in rows)),
            "note": "只读盘点；URL 可达性证据见 standards/reachability-check-20261220.json（HTTP GET）。四个字段全有值不等于规范性对齐；source_date_basis=retrieved 的日期是抓取日 2026-12-20，不是发布日期；status 仍为 gap。",
        },
        "tiers": tiers,
    }
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: 标准族 %d 条" % len(rows))
    print("分层:", json.dumps(out["meta"]["tier_counts"], ensure_ascii=False))
    print("字段缺口:", json.dumps(field_gap, ensure_ascii=False))


if __name__ == "__main__":
    main()
