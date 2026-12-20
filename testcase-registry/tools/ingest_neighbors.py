# -*- coding: utf-8 -*-
"""
邻紧标准/竞品参照摄入 -> inbox/neighbors.jsonl（候选区，闸内只读调研）。
来源：S3h_aikr_explorer.json(17) + S3h_itu_sg17.json(13) + 对照备忘已坐实 RFC/标准参照。
纪律：标准/竞品侧静态参照，未复跑；strength=gap，probe=null；不构成对齐/兼容/能力比较。
证据级别：ev=2 记作者自跑 self-run；ev=0/1 记 unspecified；无 third-party 外人复跑。
"""
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = r"D:\Workbuddy\00-总控台\发布前审查\items\UIBC-20261127-056"
INBOX = os.path.join(BASE, "inbox")
os.makedirs(INBOX, exist_ok=True)

ORG_RULES = [
    ("IETF", ("ietf", "wimse", "web bot auth", "individual internet-draft", "draft")),
    ("W3C", ("w3c", "cg ", "agent trust protocol", "agent identity", "aivs", "ai kr")),
    ("ISO-IEC", ("iso/iec", "42001", "iec", "iso ")),
]

ATYPE_RULES = [
    ("identity", ("did", "credential", "registry", "identity", "verifiable", "resolver")),
    ("delegation", ("delegation", "mandate", "scope", "authoriz", "delegate", "passport")),
    ("record-binding", ("receipt", "ledger", "proof", "record", "evidence", "attestation", "integrity", "verification")),
    ("freshness-age", ("timestamp", "expiry", "expired", "freshness", "validity")),
    ("verifiability", ("signature", "sign", "verify", "inclusion")),
]


def org_of(venue, name):
    blob = (venue + " " + name).lower()
    for org, keys in ORG_RULES:
        if any(k in blob for k in keys):
            return org
    return "OTHER"


def atype_of(what):
    low = what.lower()
    for at, keys in ATYPE_RULES:
        if any(k in low for k in keys):
            return at
    return "other"


import re
EXT_REPRO = re.compile(
    r"outside implement|separate (python|implementation)|outside implementation|independently reproduced",
    re.I)


def evidence_of(ev, evnote=""):
    # 外部实现独立复现才标 third-party；出处留名，note 限定证据边界。
    if EXT_REPRO.search(evnote or ""):
        return {"evidence_class": "third-party", "relationship": "external",
                "run_by": "外部独立实现（出处见 evnote：ATP CG issue #8, 16 Nov 2026）",
                "receipt_ref": None,
                "note": "evnote 记录外部实现用独立 Python 复现向量；系椅子转述的有限证据，非我方独立复核，不构成 DID-method 完整一致性。"}
    if ev == 2:
        return {"evidence_class": "self-run", "relationship": "internal",
                "note": "作者自跑（Run by contributor），非外人独立复跑。"}
    return {"evidence_class": "unspecified", "relationship": "unspecified",
            "note": "仅文档/静态阅读，未复跑；证据级别见 evnote。"}


def main():
    out = []
    n = 0

    # --- W3C/IETF/DIF/OIDF/OASIS 邻紧协议 ---
    exp_path = os.path.join(BASELINE, "S3h_aikr_explorer.json")
    exp = json.load(open(exp_path, encoding="utf-8"))
    for e in exp.get("entries", []):
        n += 1
        drafts = e.get("drafts") or []
        url = drafts[0][1] if drafts else None
        out.append({
            "case_id": f"TC-NB-{n:03d}",
            "title": e["name"],
            "source": {"org": org_of(e.get("venue", ""), e["name"]),
                       "ref": e["name"], "url": url, "version": e.get("ver"),
                       "source_date": None, "source_sha256": None},
            "industries": ["cross-domain"],
            "shared": True,
            "shared_basis": "跨行业信任协议参照，待复核落到具体行业；不预设对齐。",
            "assertion_type": atype_of(e.get("what", "")),
            "lgd_t": [],
            "verdict_expect": None,
            "fixture_ref": None,
            "probe": None,
            "strength": "gap",
            "capability": {
                "ai_autonomy": {"state": "gap", "note": "标准侧参照，未形成可被 AI 直接消费的断言。"},
                "pluggable": {"state": "gap", "note": "尚未接入我方夹具/探针。"},
                "regulation_fit": {"state": "partial", "note": "可作为法规/标准映射锚点；条款直达待核。"},
                "ai_friendly": {"state": "partial", "note": "已有结构化元数据，断言未机读化。"},
                "ecosystem_self_run": {"state": "gap", "note": "无可复跑探针。"},
            },
            "evidence": evidence_of(e.get("ev", 0), e.get("evnote", "")),
            "boundary_note": "标准/竞品侧静态参照，未复跑；不构成对齐、兼容或能力比较结论。",
            "tags": ["neighbor", e.get("stage_label", ""), e.get("ev_label", "")],
            "origin": "standard-source",
            "discovered_at": "2026-12-19T00:00:00Z",
            "discovered_by": "internal-research",
            "candidate_state": "needs-classification",
            "status": "gap",
            "notes": f"stage={e.get('stage_label')}; ev={e.get('ev_label')}; venue={e.get('venue')}; evnote={e.get('evnote')}",
        })

    # --- ITU-T SG17 工作项 ---
    itu_path = os.path.join(BASELINE, "S3h_itu_sg17.json")
    itu = json.load(open(itu_path, encoding="utf-8"))
    itu_arr = itu if isinstance(itu, list) else itu.get("entries") or next(v for v in itu.values() if isinstance(v, list))
    for x in itu_arr:
        n += 1
        out.append({
            "case_id": f"TC-NB-{n:03d}",
            "title": f"[{x.get('code')}] {x.get('title')}",
            "source": {"org": "ITU-T", "ref": f"{x.get('code')} {x.get('question')}",
                       "url": None, "version": None, "source_date": x.get("target"),
                       "source_sha256": None},
            "industries": ["cross-domain"],
            "shared": True,
            "shared_basis": "ITU 安全/韧性工作项，跨行业参照；agentic AI 仅描述提及，无独立判定条目。",
            "assertion_type": "other",
            "lgd_t": [],
            "verdict_expect": None,
            "fixture_ref": None,
            "probe": None,
            "strength": "gap",
            "capability": {
                "ai_autonomy": {"state": "gap", "note": "标准工作项，无可消费断言。"},
                "pluggable": {"state": "gap", "note": "未接探针。"},
                "regulation_fit": {"state": "partial", "note": "ITU 工作程序页一手条目；编号二手口径待核。"},
                "ai_friendly": {"state": "partial", "note": "结构化编号/标题/目标期。"},
                "ecosystem_self_run": {"state": "gap", "note": "无可复跑探针。"},
            },
            "evidence": {"evidence_class": "unspecified", "relationship": "unspecified",
                         "note": "SG17 工作程序页一手只读；二手圆桌编号未逐条命中，记 UNVERIFIED。"},
            "boundary_note": "ITU 工作项参照；非我方判定用例，不代表我方对齐或采纳。",
            "tags": ["neighbor", "ITU-T", "SG17"],
            "origin": "standard-source",
            "discovered_at": "2026-12-19T00:00:00Z",
            "discovered_by": "internal-research",
            "candidate_state": "needs-classification",
            "status": "gap",
            "notes": f"target={x.get('target')}; 二手口径 UNVERIFIED 项见 S3h §4。",
        })

    # --- 对照备忘已坐实的 RFC/标准参照（条款直达待核）---
    refs = [
        ("RFC 8032 §7.1", "Ed25519 签名测试向量", "verifiability", "IETF"),
        ("RFC 9162", "Merkle 树包含证明（SHA-256 收据）", "record-binding", "IETF"),
        ("RFC 9942", "COSE Receipts 可验证数据结构", "record-binding", "IETF"),
        ("RFC 8785", "JSON 规范化 JCS（签名载荷规范化）", "verifiability", "IETF"),
        ("RFC 9421", "HTTP 消息签名", "verifiability", "IETF"),
        ("RFC 9530", "协议族签名相关", "verifiability", "IETF"),
        ("W3C DID Core", "去中心化标识符核心文档", "identity", "W3C"),
        ("ISO/IEC 42001:2023", "AI 管理体系（组织层，非同层判定向量）", "other", "ISO-IEC"),
    ]
    for ref, desc, at, org in refs:
        n += 1
        out.append({
            "case_id": f"TC-NB-{n:03d}",
            "title": f"{ref} — {desc}",
            "source": {"org": org, "ref": ref, "url": None, "version": None,
                       "source_date": None, "source_sha256": None},
            "industries": ["cross-domain"],
            "shared": True,
            "shared_basis": "底层密码学/身份标准，跨行业共用；条款原文待核。",
            "assertion_type": at,
            "lgd_t": [],
            "verdict_expect": None,
            "fixture_ref": None,
            "probe": None,
            "strength": "gap",
            "capability": {
                "ai_autonomy": {"state": "gap", "note": "标准参照，未生成断言。"},
                "pluggable": {"state": "partial", "note": "向量可被夹具复用（如 RFC8032 向量）。"},
                "regulation_fit": {"state": "partial", "note": "法规/标准映射底层锚点；未读原文条款。"},
                "ai_friendly": {"state": "partial", "note": "编号/描述结构化。"},
                "ecosystem_self_run": {"state": "gap", "note": "我方复跑探针待绑。"},
            },
            "evidence": {"evidence_class": "unspecified", "relationship": "unspecified",
                         "note": "对照备忘引用；未读原文、未核版本时效，正式引用前须一手直达核查。"},
            "boundary_note": "底层标准参照；不构成我方合规或兼容主张。",
            "tags": ["neighbor", "RFC" if org == "IETF" else "standard"],
            "origin": "standard-source",
            "discovered_at": "2026-12-19T00:00:00Z",
            "discovered_by": "internal-research",
            "candidate_state": "needs-classification",
            "status": "gap",
            "notes": "对照备忘引用，条款直达与版本待核。",
        })

    path = os.path.join(INBOX, "neighbors.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        for c in out:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"邻紧参照摄入 {len(out)} 条 -> {path}")


if __name__ == "__main__":
    main()
