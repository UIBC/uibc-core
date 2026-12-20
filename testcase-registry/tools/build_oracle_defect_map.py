# -*- coding: utf-8 -*-
"""
预言机 ↔ 历史缺陷互链离线对照（闸内备料）
经失败码 code_id 桥接：缺陷候选失败码 与 预言机 grounds.code_id 求交集，
得到缺陷—预言机间接候选。分级：code-bridged（失败码桥接）/ no-bridge（无共同失败码）。
不回填预言机 linked_case_id，不猜配；桥接为间接对应，须人工复核。
纪律：utf-8 显式编码；闸内离线，不触达远端。
"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORACLE = os.path.join(BASE, "oracle", "oracle.jsonl")
DEFECT_MAP = os.path.join(BASE, "exports", "defect-case-map.json")
OUT = os.path.join(BASE, "exports", "oracle-defect-map.json")


def load_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    oracles = load_jsonl(ORACLE)
    defects = json.load(open(DEFECT_MAP, "r", encoding="utf-8")) if os.path.exists(DEFECT_MAP) else {"defects": []}

    # code_id -> [oracle_id]
    code_oracle = {}
    for o in oracles:
        for g in o.get("grounds", []):
            cid = g.get("code_id")
            if cid:
                code_oracle.setdefault(cid, []).append(o["oracle_id"])

    # 缺陷 -> 候选失败码
    defect_rows = []
    for d in defects.get("defects", []):
        codes = [c["code_id"] for c in d["candidate_codes"]]
        bridged = sorted({orc for cid in codes for orc in code_oracle.get(cid, [])})
        defect_rows.append({
            "defect_id": d["defect_id"],
            "summary": d["summary"],
            "candidate_codes": codes,
            "bridged_oracles": bridged,
            "link_status": "code-bridged" if bridged else "no-bridge",
        })

    # 反向：预言机 -> 关联缺陷
    oracle_rows = []
    for o in oracles:
        ocodes = [g.get("code_id") for g in o.get("grounds", []) if g.get("code_id")]
        related = [d["defect_id"] for d in defect_rows if any(c in ocodes for c in d["candidate_codes"])]
        oracle_rows.append({
            "oracle_id": o["oracle_id"],
            "case": o["case"],
            "kind": o["kind"],
            "grounds_codes": ocodes,
            "related_defects": related,
            "link_status": "code-bridged" if related else "no-bridge",
        })

    out = {
        "meta": {
            "oracle_total": len(oracles),
            "defect_total": len(defect_rows),
            "oracle_bridged": sum(1 for r in oracle_rows if r["link_status"] == "code-bridged"),
            "defect_bridged": sum(1 for r in defect_rows if r["link_status"] == "code-bridged"),
            "note": "桥接经失败码间接对应，未经人工确认，不回填 linked_case_id；无共同失败码的缺陷/预言机暂不挂接。",
        },
        "defects": defect_rows,
        "oracles": oracle_rows,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: 预言机 %d / 缺陷 %d" % (len(oracles), len(defect_rows)))
    print("预言机桥接:", out["meta"]["oracle_bridged"], " 缺陷桥接:", out["meta"]["defect_bridged"])


if __name__ == "__main__":
    main()
