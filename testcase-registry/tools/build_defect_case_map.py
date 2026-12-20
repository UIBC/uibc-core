# -*- coding: utf-8 -*-
"""
缺陷 ↔ 用例互链离线对照（闸内备料）
依据缺陷根因/夹具/检查码，给出候选失败码、断言类型与候选用例；
全部为 review-needed 候选，不自动回填 defects.linked_cases，不脚本猜配。
纪律：utf-8 显式编码；闸内离线，不触达远端。
"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFECTS = os.path.join(BASE, "defects", "defects.jsonl")
CASES = os.path.join(BASE, "cases", "local-core.jsonl")
CODES = os.path.join(BASE, "codes", "codes.jsonl")
OUT = os.path.join(BASE, "exports", "defect-case-map.json")

# 缺陷 -> 主题候选映射（人工主题判断，依据见 basis；待人工复核）
TOPIC = {
    "DEF-001": {
        "codes": ["CODE-002", "CODE-007"],
        "assertion": ["integrity", "record-binding"],
        "probe_kw": ["evidence_identity"],
        "basis": "根因：完整性检查可被攻击者重算、无密封；对应 S1 布局 / S6 签名密封。",
    },
    "DEF-002": {
        "codes": [],
        "assertion": ["evidence-preservation", "interoperability"],
        "probe_kw": [],
        "basis": "第二证据流未重提；测试覆盖缺口，无直接失败码。",
    },
    "DEF-003": {
        "codes": [],
        "assertion": ["reproducibility"],
        "probe_kw": [],
        "basis": "签名路径无压力覆盖；流程覆盖缺口，无直接失败码。",
    },
    "DEF-004": {
        "codes": [],
        "assertion": ["record-binding"],
        "probe_kw": [],
        "basis": "证书绑定测试用字节相同包；夹具设计缺陷，无直接失败码。",
    },
    "DEF-005": {
        "codes": [],
        "assertion": [],
        "probe_kw": [],
        "basis": "文档命令凭记忆编写；docs 类，无可执行用例对应。",
    },
    "DEF-006": {
        "codes": [],
        "assertion": [],
        "probe_kw": [],
        "basis": "文档基准预期偏离 EXPECTED.md；docs 类，无可执行用例对应。",
    },
    "DEF-007": {
        "codes": ["CODE-003"],
        "assertion": ["identity"],
        "probe_kw": ["actor_attribution"],
        "basis": "S2 身份未读 agent_id；对应主体标识检查 S2。",
    },
    "DEF-008": {
        "codes": ["CODE-005"],
        "assertion": ["integrity"],
        "probe_kw": ["field_coverage"],
        "basis": "payload_hash 无人读；内容哈希 / 字段覆盖缺口。",
    },
    "DEF-009": {
        "codes": ["CODE-003", "CODE-008"],
        "assertion": ["identity", "evidence-preservation"],
        "probe_kw": ["field_coverage"],
        "basis": "evidence_id 无存在性 / 唯一性；主体标识 / 索引摘要检查。",
    },
    "DEF-010": {
        "codes": [],
        "assertion": ["verifiability"],
        "probe_kw": ["compare_sut_results"],
        "basis": "机器报告含 CJK；可解析性 / AI 友好，无 S 检查码直接对应。",
    },
    "DEF-011": {
        "codes": ["CODE-019"],
        "assertion": ["reproducibility"],
        "probe_kw": ["compare_sut_results"],
        "basis": "复现命令嵌绝对路径；摘要可解析 / 可复现性。",
    },
}


def load_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    defects = load_jsonl(DEFECTS)
    cases = load_jsonl(CASES)
    codes = {c["code_id"]: c["code"] for c in load_jsonl(CODES)}

    mapped = []
    for d in defects:
        did = d["defect_id"]
        t = TOPIC.get(did, {"codes": [], "assertion": [], "probe_kw": [], "basis": "未做主题映射，待人工复核。"})

        # 候选用例：探针关键词命中 probe.cmd，或断言类型命中
        kw_cases, at_cases = [], []
        for c in cases:
            cmd = (c.get("probe") or {}).get("cmd", "")
            if any(k in cmd for k in t["probe_kw"]):
                kw_cases.append(c["case_id"])
            if c.get("assertion_type") in t["assertion"]:
                at_cases.append(c["case_id"])

        code_refs = [{"code_id": cid, "code": codes.get(cid)} for cid in t["codes"]]
        has_code = bool(t["codes"])
        has_kw = bool(kw_cases)
        has_at = bool(at_cases)
        if has_code or has_kw:
            link_status = "strong-candidate"
        elif has_at:
            link_status = "weak-candidate"
        else:
            link_status = "no-executable-case"
        mapped.append({
            "defect_id": did,
            "category": d["category"],
            "summary": d["summary"],
            "basis": t["basis"],
            "candidate_codes": code_refs,
            "candidate_assertion": t["assertion"],
            "candidate_probe_cases": kw_cases,
            "candidate_assertion_cases": at_cases,
            "link_status": link_status,
            "note": "strong=失败码/探针命中；weak=仅断言主题泛化、需收敛；候选均须人工复核后回填，脚本未猜配。",
        })

    out = {
        "meta": {
            "defect_total": len(defects),
            "strong_candidate": sum(1 for m in mapped if m["link_status"] == "strong-candidate"),
            "weak_candidate": sum(1 for m in mapped if m["link_status"] == "weak-candidate"),
            "no_executable_case": sum(1 for m in mapped if m["link_status"] == "no-executable-case"),
            "note": "候选对应未经人工确认，不写入 defects.linked_cases；docs/process 类无直接可执行用例。",
        },
        "defects": mapped,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: 缺陷对照 %d 条" % len(defects))
    print("强候选:", out["meta"]["strong_candidate"],
          " 弱候选:", out["meta"]["weak_candidate"],
          " 无可执行用例:", out["meta"]["no_executable_case"])


if __name__ == "__main__":
    main()
