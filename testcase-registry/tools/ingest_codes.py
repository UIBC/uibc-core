# -*- coding: utf-8 -*-
"""失败码词典库摄入：从 basis.py 与 refusal_reason.py 现读失败码族。
只读导入，不改源模块；第三方词表与我方检查码分归属登记。
"""
import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(r"D:\Workbuddy\uibc-core-clean\uibc_core")
sys.path.insert(0, str(SRC))

import basis  # noqa: E402
import refusal_reason as rr  # noqa: E402

OUT = ROOT / "codes" / "codes.jsonl"


def fp(rec):
    return hashlib.sha256(f"{rec['code_id']}|{rec['code']}|{rec['ownership']}".encode("utf-8")).hexdigest()[:16]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    n = 0

    # 我方核验检查码 S0–S19
    for cid, b in basis.BASIS.items():
        n += 1
        rows.append({
            "code_id": f"CODE-{n:03d}",
            "code": cid,
            "ownership": "ours",
            "family": "ours-check",
            "description": b.get("note", ""),
            "basis_class": b.get("class", "none"),
            "citation": b.get("citation", ""),
            "assertion_type": "unspecified",
            "status": "draft",
        })

    # 第三方草稿拒绝码（闭合集合，优先级按草案顺序）
    for code in rr.FIVE:
        n += 1
        rows.append({
            "code_id": f"CODE-{n:03d}",
            "code": code,
            "ownership": "third-party",
            "family": "third-party-refusal",
            "description": "第三方闭合拒绝码；首适用值为准，不得增删。",
            "basis_class": "direct",
            "citation": "draft-li-rttp-iqa-addressing-02 §6.1/§8.1",
            "assertion_type": "unspecified",
            "status": "draft",
        })

    # 第三方检查码（10 项）
    for code in rr.CHECKS:
        n += 1
        rows.append({
            "code_id": f"CODE-{n:03d}",
            "code": code,
            "ownership": "third-party",
            "family": "third-party-check",
            "description": "第三方草稿检查项；首失败即裁决。",
            "basis_class": "direct",
            "citation": "draft-li-rttp-iqa-addressing-02 §6.1/§7.2/§8.1",
            "assertion_type": "unspecified",
            "status": "draft",
        })

    # 开放问题（草案未决，不塌缩为通过/拒绝）
    for code in rr.OPEN_QUESTIONS:
        n += 1
        rows.append({
            "code_id": f"CODE-{n:03d}",
            "code": code,
            "ownership": "third-party",
            "family": "open-question",
            "description": "草案保留的边界问题，结论 ambiguous，不并三值判词。",
            "basis_class": "direct",
            "citation": "draft-li-rttp-iqa-addressing-02 §6.1",
            "assertion_type": "unspecified",
            "status": "draft",
        })

    # 畸形兜底 token（我方自定，不属他方词表）
    n += 1
    rows.append({
        "code_id": f"CODE-{n:03d}",
        "code": rr.MALFORMED,
        "ownership": "ours",
        "family": "malformed",
        "description": "我方对畸形/不可解析字节的兜底 token；参考读取器会抛错，不在他方语料成员出现。",
        "basis_class": "none",
        "citation": "",
        "assertion_type": "unspecified",
        "status": "draft",
    })

    for r in rows:
        r["fingerprint"] = fp(r)

    from collections import Counter
    fam = Counter(r["family"] for r in rows)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"OK: {len(rows)} 条失败码 -> {OUT}")
    print("族分布:", dict(fam))


if __name__ == "__main__":
    main()
