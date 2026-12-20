# -*- coding: utf-8 -*-
"""
主库指纹回填（闸内离线）
复用 build_registry.fingerprint 同一算法，为 local-core.jsonl 每条补算指纹并落盘，
使数据源与导出 registry 一致；指纹为确定性派生字段，不改其他字段。
校验：指纹非空、主库内唯一；utf-8 显式编码；闸内离线。
"""
import hashlib
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(BASE, "cases", "local-core.jsonl")


def fingerprint(case):
    src = case.get("source", {})
    probe = case.get("probe") or {}
    raw = "|".join([
        case["case_id"], src.get("org", ""), src.get("ref", ""),
        case.get("assertion_type", ""), case.get("fixture_ref") or "",
        probe.get("cmd", ""),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def content_key(r):
    """除 case_id/fingerprint 外的内容指纹，用于识别上游重复录入。"""
    blob = {k: v for k, v in r.items() if k not in ("case_id", "fingerprint")}
    return json.dumps(blob, ensure_ascii=False, sort_keys=True)


def main():
    with open(CASES, "r", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]

    seen, dup = {}, []
    content_groups = {}
    for r in rows:
        fp = fingerprint(r)
        if fp in seen:
            dup.append((r["case_id"], seen[fp]))
        seen[fp] = r["case_id"]
        r["fingerprint"] = fp
        ck = content_key(r)
        content_groups.setdefault(ck, []).append(r["case_id"])

    if dup:
        raise ValueError("指纹重复: %s" % dup)

    duplicates = {k: v for k, v in content_groups.items() if len(v) > 1}
    with open(CASES, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print("OK: 回填指纹 %d 条，唯一 %d" % (len(rows), len(seen)))
    if duplicates:
        for cids in duplicates.values():
            print("  内容重复待回源核对:", cids)


if __name__ == "__main__":
    main()
