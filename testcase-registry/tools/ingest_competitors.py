# -*- coding: utf-8 -*-
"""
竞品/邻域实现参照摄入 -> inbox/competitors.jsonl（候选区，闸内只读调研）。
来源：竞品同尺_17家_20261207实测.md（2026-12-06 GitHub 树读数，体量观测，证据级别 unspecified）。
纪律：体量读数为单时点，不构成能力/合规比较；不写排名/领先主张；排除我方仓。
"""
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = r"D:\Workbuddy\00-总控台\发布前审查\竞品同尺_17家_20261207实测.md"
INBOX = os.path.join(BASE, "inbox")
os.makedirs(INBOX, exist_ok=True)

ROW = re.compile(r"^\|\s*\[([^\]]+)\]\(([^)]+)\)\s*\|(.*)\|\s*$")


def atype_for(name, url):
    blob = (name + " " + url).lower()
    if any(k in blob for k in ("trillian", "tessera", "merkle", "rekor", "transparency", "probityai", "evidence-vectors")):
        return "record-binding"
    if any(k in blob for k in ("slsa", "attestation", "vex", "witness", "in-toto", "sigstore")):
        return "integrity"
    if any(k in blob for k in ("tuf", "opentimestamps", "timestamp")):
        return "evidence-preservation"
    return "other"


def main():
    rows = []
    for line in open(SRC, encoding="utf-8"):
        m = ROW.match(line.strip())
        if not m:
            continue
        name, url, rest = m.group(1), m.group(2), m.group(3)
        cells = [c.strip() for c in rest.split("|")]
        if len(cells) < 9:
            continue
        if name.lower().startswith("uibc"):
            continue  # 排除我方仓
        rows.append((name, url, cells))

    out = []
    n = 0
    for name, url, c in rows:
        n += 1
        stars, fork, contrib, pr, release, files, kb, wf, testpy = c[:9]
        out.append({
            "case_id": f"TC-CP-{n:03d}",
            "title": f"竞品/邻域参照: {name}",
            "source": {"org": "COMPETITOR", "ref": name, "url": url, "version": release,
                       "source_date": "2026-12-06", "source_sha256": None},
            "industries": ["cross-domain"],
            "shared": True,
            "shared_basis": "信任基础设施邻域实现参照，跨行业；对标维度待复核。",
            "assertion_type": atype_for(name, url),
            "lgd_t": [],
            "verdict_expect": None,
            "fixture_ref": None,
            "probe": None,
            "strength": "gap",
            "capability": {
                "ai_autonomy": {"state": "gap", "note": "竞品仓未解析为可消费断言。"},
                "pluggable": {"state": "gap", "note": "未接我方夹具/探针。"},
                "regulation_fit": {"state": "gap", "note": "邻域实现，法规映射待逐条核。"},
                "ai_friendly": {"state": "partial", "note": "体量读数结构化；断言未机读化。"},
                "ecosystem_self_run": {"state": "gap", "note": "无可复跑探针。"},
            },
            "evidence": {"evidence_class": "unspecified", "relationship": "unspecified",
                         "run_by": None, "receipt_ref": None,
                         "note": "2026-12-06 GitHub 树递归/API 单时点体量读数；非第三方独立实测，不代表对方实现被验证，也不计为我方被测件自跑通过。"},
            "boundary_note": "体量（文件/字节/workflow/test 文件/星标/fork/贡献者/PR）为单时点读数；不构成能力、合规或领先比较，对外不写排名。",
            "tags": ["competitor", "peer-benchmark"],
            "origin": "competitor",
            "discovered_at": "2026-12-19T00:00:00Z",
            "discovered_by": "internal-research",
            "candidate_state": "needs-classification",
            "status": "gap",
            "notes": f"stars={stars}; fork={fork}; contributors={contrib}; open_pr={pr}; release={release}; files={files}; kb={kb}; workflow={wf}; test_py={testpy}",
        })

    path = os.path.join(INBOX, "competitors.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        for c in out:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"竞品参照摄入 {len(out)} 条 -> {path}")


if __name__ == "__main__":
    main()
