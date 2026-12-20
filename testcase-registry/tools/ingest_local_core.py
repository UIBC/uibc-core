# -*- coding: utf-8 -*-
"""
摄入本地既有套件 -> cases/local-core.jsonl（闸内离线，只读源仓）。
映射规则落规则层，逐条复核在后续批次；status 一律 draft。
判词字段各套件不一：expect_state / expect / bool / 无；非三值状态保留原值进 notes。
"""
import json
import os
import re
import glob

ROOT = r"D:\Workbuddy\uibc-core-clean"
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES_DIR = os.path.join(BASE, "cases")
os.makedirs(CASES_DIR, exist_ok=True)

VEC_TYPE = {
    "authority-age": "freshness-age",
    "authority-age-boundary": "freshness-age",
    "authority-quorum": "quorum",
    "tlog-inclusion": "evidence-preservation",
}

CROSSWALK_ORG = {
    "21cfr11": "REGULATION", "eu-mdr-2017-745": "REGULATION",
    "iec-62304-2006-a1": "IEC", "iso-14971-2019": "ISO",
    "nist-sp800-53r5-au": "OTHER", "tool-contract": "INTERNAL",
}
CROSSWALK_IND = {
    "21cfr11": ["medical-device"], "eu-mdr-2017-745": ["medical-device"],
    "iec-62304-2006-a1": ["medical-device"], "iso-14971-2019": ["medical-device"],
    "nist-sp800-53r5-au": ["cross-domain"], "tool-contract": ["cross-domain"],
}


def norm_verdict(v):
    if v is None:
        return None, None
    if isinstance(v, bool):
        return ("PASS" if v else "FAIL"), None
    s = str(v)
    if s in ("PASS", "FAIL", "INCONCLUSIVE", "SKIP"):
        return s, None
    return None, s


def base_capability(vec_fit):
    return {
        "ai_autonomy": {"state": "partial", "note": "结构化断言，边界仍需人工解读；待 AI 可直接消费。"},
        "pluggable": {"state": "covered", "note": "夹具/向量按目录独立挂载，可单独替换。"},
        "regulation_fit": {"state": vec_fit, "note": "可映射法规标准条款；crosswalk 条目已挂，其余待挂。"},
        "ai_friendly": {"state": "covered", "note": "JSON 机读、字段稳定。"},
        "ecosystem_self_run": {"state": "partial", "note": "部分可命令行复跑；待纳入流水线自动触发。"},
    }


def main():
    out = []
    n = {"CW": 0, "VEC": 0, "FC": 0, "FIX": 0}

    # ---- crosswalk ----
    for p in sorted(glob.glob(os.path.join(ROOT, "crosswalk", "*.json"))):
        key = os.path.splitext(os.path.basename(p))[0]
        d = json.load(open(p, encoding="utf-8"))
        for cl in d.get("clauses", []):
            n["CW"] += 1
            vid = f"TC-CW-{n['CW']:03d}"
            probe = cl.get("probe")
            out.append({
                "case_id": vid,
                "title": cl.get("id", ""),
                "source": {
                    "org": CROSSWALK_ORG.get(key, "OTHER"),
                    "ref": cl.get("id", ""),
                    "url": cl.get("url"),
                    "version": None, "source_date": None, "source_sha256": None,
                },
                "industries": CROSSWALK_IND.get(key, ["cross-domain"]),
                "shared": False,
                "shared_basis": None,
                "assertion_type": "record-binding",
                "lgd_t": ["T3-criterion-under-test", "T4-description-claim"],
                "verdict_expect": None,
                "fixture_ref": None,
                "probe": probe,
                "strength": cl.get("strength", "partial"),
                "capability": base_capability("covered" if CROSSWALK_IND.get(key) == ["medical-device"] else "partial"),
                "evidence": {"evidence_class": "self-run", "relationship": "internal",
                             "run_by": None, "receipt_ref": None,
                             "note": "本地对照映射；未获第三方独立复核。"},
                "boundary_note": cl.get("reason", ""),
                "tags": ["crosswalk", key],
                "status": "draft",
                "notes": cl.get("carrier") and f"carrier: {'; '.join(cl['carrier'])}" or None,
            })

    # ---- vectors ----
    for dirname, atype in VEC_TYPE.items():
        p = os.path.join(ROOT, "vectors", dirname, "cases.json")
        if not os.path.isfile(p):
            continue
        d = json.load(open(p, encoding="utf-8"))
        header = (d.get("what_this_is", "") or "") + " " + (d.get("note", "") or "")
        org = "IETF" if re.search(r"IETF|WIMSE|draft-", header) else "INTERNAL"
        for c in d.get("cases", []):
            n["VEC"] += 1
            vid = f"TC-VEC-{n['VEC']:03d}"
            raw_v = c.get("expect_state", c.get("expect"))
            lifecycle = None
            verdict = None
            note_raw = None
            if raw_v in ("CURRENT", "CHANGED"):
                lifecycle = raw_v  # 生命周期状态，不并入判词
            elif raw_v is None:
                verdict = "INCONCLUSIVE"  # 畸形/不可评估输入，无法形成结论
                note_raw = "原套件无判词；输入畸形或不可评估，归 INCONCLUSIVE，待复核"
            else:
                verdict, note_raw = norm_verdict(raw_v)
            out.append({
                "case_id": vid,
                "title": c.get("id", ""),
                "source": {
                    "org": org,
                    "ref": f"{dirname}/{c.get('id','')}",
                    "url": None, "version": None, "source_date": d.get("as_of"),
                    "source_sha256": None,
                },
                "industries": ["cross-domain"],
                "shared": True,
                "shared_basis": "记录层信任断言（时效/法定人数/日志纳入）在医械与通用 AI 治理共用；待逐条复核。",
                "assertion_type": atype,
                "lgd_t": ["T1-negative-control", "T3-criterion-under-test"],
                "verdict_expect": verdict,
                "lifecycle_state": lifecycle,
                "fixture_ref": f"vectors/{dirname}/{c.get('id','')}",
                "probe": None,
                "strength": "partial",
                "capability": base_capability("partial"),
                "evidence": {"evidence_class": "self-run", "relationship": "internal",
                             "run_by": None, "receipt_ref": None,
                             "note": "本地向量；未获第三方独立复核。"},
                "boundary_note": c.get("why"),
                "tags": ["vector", dirname],
                "status": "draft",
                "notes": note_raw,
            })

    # ---- failure_corpus ----
    for p in sorted(glob.glob(os.path.join(ROOT, "failure_corpus", "F-*.json"))):
        d = json.load(open(p, encoding="utf-8"))
        n["FC"] += 1
        vid = f"TC-FC-{n['FC']:03d}"
        out.append({
            "case_id": vid,
            "title": d.get("summary", ""),
            "source": {"org": "INTERNAL", "ref": d.get("id", ""), "url": None,
                       "version": None, "source_date": d.get("date"), "source_sha256": None},
            "industries": ["cross-domain"],
            "shared": True,
            "shared_basis": "完整性/抗篡改负向教训跨行业共用；待逐条复核。",
            "assertion_type": "integrity",
            "lgd_t": ["T1-negative-control"],
            "verdict_expect": "FAIL",
            "fixture_ref": d.get("fixture_ref"),
            "probe": None,
            "strength": "gap",
            "capability": base_capability("gap"),
            "evidence": {"evidence_class": "self-run", "relationship": "internal",
                         "run_by": None, "receipt_ref": None,
                         "note": "red-team 夹具设计发现，非运行判器检出；不得记为外人实测。"},
            "boundary_note": d.get("lesson", ""),
            "tags": ["failure-corpus", d.get("category", "")],
            "status": "draft",
            "notes": f"root_cause: {d.get('root_cause','')} | fix: {d.get('fix','')}",
        })

    # ---- fixtures（夹具台账，待绑断言）----
    fix_root = os.path.join(ROOT, "fixtures")
    skip_ext = (".py", ".md")
    for fname in sorted(os.listdir(fix_root)):
        p = os.path.join(fix_root, fname)
        if os.path.isfile(p) and fname.endswith(skip_ext):
            continue
        if fname.startswith("_"):
            continue
        n["FIX"] += 1
        vid = f"TC-FIX-{n['FIX']:03d}"
        low = fname.lower()
        if "malicious" in low or "keyswap" in low or "tampered" in low or "deleted" in low \
                or "duplicated" in low or "reordered" in low or "migrated" in low:
            role = "negative-fixture"
        elif "clean" in low:
            role = "positive-fixture"
        else:
            role = "scenario-fixture"
        out.append({
            "case_id": vid,
            "title": f"夹具: {fname}",
            "source": {"org": "INTERNAL", "ref": f"fixtures/{fname}", "url": None,
                       "version": None, "source_date": None, "source_sha256": None},
            "industries": ["cross-domain"],
            "shared": True,
            "shared_basis": "正/反例夹具跨行业复用；待绑定具体断言后复核。",
            "assertion_type": "other",
            "lgd_t": ["T1-negative-control"],
            "verdict_expect": None,
            "fixture_ref": f"fixtures/{fname}",
            "probe": None,
            "strength": "gap",
            "capability": base_capability("gap"),
            "evidence": {"evidence_class": "self-run", "relationship": "internal",
                         "run_by": None, "receipt_ref": None,
                         "note": "夹具台账，尚未绑定可执行断言；未获第三方复核。"},
            "boundary_note": "夹具本身不是结论；须绑定探针与预期判词后才算用例。",
            "tags": ["fixture", role],
            "status": "draft",
            "notes": None,
        })

    out_path = os.path.join(CASES_DIR, "local-core.jsonl")
    with open(out_path, "w", encoding="utf-8") as f:
        for c in out:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    print(f"摄入完成: CW={n['CW']} VEC={n['VEC']} FC={n['FC']} 合计={len(out)} -> {out_path}")


if __name__ == "__main__":
    main()
