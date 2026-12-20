# -*- coding: utf-8 -*-
"""
夹具 ↔ 断言互链离线对照（闸内备料）
对 11 条 FIX 夹具逐条列可绑断言/失败码/关联缺陷候选；按探针内联引用与夹具名主题匹配。
分级：bound-to-probe（已被探针引用）/ unbound-with-topic（待绑、有主题候选）/
unbound-no-topic（主题不明待核）。不回填 FIX 的 assertion_type，不猜配。
纪律：utf-8 显式编码；闸内离线，不触达远端。
"""
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(BASE, "cases", "local-core.jsonl")
CODES = os.path.join(BASE, "codes", "codes.jsonl")
DEFECT_MAP = os.path.join(BASE, "exports", "defect-case-map.json")
OUT = os.path.join(BASE, "exports", "fixture-assertion-map.json")

# 夹具名关键词 -> 主题候选（弱候选，待人工复核）
TOPIC = {
    "clean": {"assertion": ["record-binding"], "codes": ["CODE-002"], "defects": [],
              "basis": "合法基线包，验证接受面与记录绑定。"},
    "tampered": {"assertion": ["integrity", "record-binding"], "codes": ["CODE-002", "CODE-007"], "defects": ["DEF-001"],
                 "basis": "篡改包，检出完整性/签名破坏。"},
    "malicious-keyswap": {"assertion": ["record-binding"], "codes": ["CODE-007"], "defects": [],
                          "basis": "密钥替换夹具，绑定/密钥钉扎待验。"},
    "malicious": {"assertion": ["integrity"], "codes": ["CODE-007"], "defects": ["DEF-001"],
                  "basis": "自洽伪造包，依赖密封检出；关联 DEF-001。"},
    "duplicated": {"assertion": ["evidence-preservation"], "codes": ["CODE-008"], "defects": ["DEF-009"],
                   "basis": "重复条目夹具，索引唯一性/存在性。"},
    "deleted": {"assertion": ["evidence-preservation", "freshness-age"], "codes": [], "defects": [],
                "basis": "删除条目夹具，证据留存/新鲜度。"},
    "migrated": {"assertion": ["freshness-age", "interoperability"], "codes": [], "defects": ["DEF-003"],
                 "basis": "迁移包夹具，跨版本/互操作。"},
    "reordered": {"assertion": ["record-binding"], "codes": ["CODE-012"], "defects": [],
                  "basis": "重排包，序列化规范化/成员唯一性。"},
    "aee-record-binding": {"assertion": ["record-binding"], "codes": [], "defects": [],
                           "basis": "记录绑定夹具。"},
    "bid": {"assertion": ["identity", "delegation"], "codes": [], "defects": [],
            "basis": "委托/身份夹具；主库暂无 identity 断言，待补。"},
    "rec734": {"assertion": [], "codes": [], "defects": [],
               "basis": "夹具来源待核（疑似 RFC 向量），暂无可配断言。"},
}


def load_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def topic_for(name):
    for key, val in TOPIC.items():
        if key in name:
            return key, val
    return None, {"assertion": [], "codes": [], "defects": [], "basis": "未识别主题，待人工复核。"}


def main():
    cases = load_jsonl(CASES)
    code_names = {c["code_id"]: c["code"] for c in load_jsonl(CODES)}

    # 探针命令内联引用的夹具 -> 用例
    probe_fixture = {}
    for c in cases:
        cmd = (c.get("probe") or {}).get("cmd", "")
        for m in re.findall(r"fixtures/[A-Za-z0-9_.\-]+", cmd):
            probe_fixture.setdefault(m.split("/")[-1], []).append(c["case_id"])

    defects = json.load(open(DEFECT_MAP, "r", encoding="utf-8")) if os.path.exists(DEFECT_MAP) else {"defects": []}
    defect_summary = {d["defect_id"]: d["summary"] for d in defects.get("defects", [])}

    fix = [c for c in cases if c["case_id"].startswith("TC-FIX")]
    mapped = []
    for f in fix:
        ref = f["fixture_ref"]
        base = ref.split("/")[-1]
        bound = probe_fixture.get(base, [])
        _, topic = topic_for(base)
        code_refs = [{"code_id": cid, "code": code_names.get(cid)} for cid in topic["codes"]]
        defect_refs = [{"defect_id": did, "summary": defect_summary.get(did)} for did in topic["defects"]]

        if bound:
            status = "bound-to-probe"
        elif topic["assertion"] or topic["codes"]:
            status = "unbound-with-topic"
        else:
            status = "unbound-no-topic"

        mapped.append({
            "case_id": f["case_id"],
            "fixture_ref": ref,
            "fixture_base": base,
            "bound_probe_cases": bound,
            "candidate_assertion": topic["assertion"],
            "candidate_codes": code_refs,
            "related_defects": defect_refs,
            "link_status": status,
            "basis": topic["basis"],
            "note": "候选须人工复核后回填；当前 FIX 断言类型保持 other，夹具本身不是结论。",
        })

    out = {
        "meta": {
            "fixture_total": len(fix),
            "bound_to_probe": sum(1 for m in mapped if m["link_status"] == "bound-to-probe"),
            "unbound_with_topic": sum(1 for m in mapped if m["link_status"] == "unbound-with-topic"),
            "unbound_no_topic": sum(1 for m in mapped if m["link_status"] == "unbound-no-topic"),
            "note": "候选对应未经人工确认，不回填 FIX 断言；探针内联夹具为强对应，主题映射为弱候选。",
        },
        "fixtures": mapped,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: 夹具对照 %d 条" % len(fix))
    print("已挂探针:", out["meta"]["bound_to_probe"],
          " 待绑有主题:", out["meta"]["unbound_with_topic"],
          " 主题不明:", out["meta"]["unbound_no_topic"])


if __name__ == "__main__":
    main()
