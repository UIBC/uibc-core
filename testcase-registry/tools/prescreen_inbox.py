# -*- coding: utf-8 -*-
"""
候选区离线预检脚本（闸内 SELF 备料，不提升进主库、不触达远端）
对 inbox 候选逐条跑五项提升判据：
  1 enum_valid        取值在冻结枚举内
  2 fingerprint_unique 指纹非空，与主库及候选内部不重复
  3 reproducible      有可执行探针或夹具（竞品/邻紧静态参照预期不满足）
  4 evidence_consistent 证据级别与观测性质一致；third-party 须留名，不冒充外人实测
  5 industry_fit      行业位合法且非空，共用依据明确
输出 exports/inbox-prescreen.json；不改候选状态（仍 needs-classification）。
"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(BASE, "cases", "local-core.jsonl")
REVIEW = os.path.join(BASE, "exports", "inbox-review.json")
ENUMS = os.path.join(BASE, "enums.json")
OUT = os.path.join(BASE, "exports", "inbox-prescreen.json")

CHECK_KEYS = ["enum_valid", "fingerprint_unique", "reproducible",
              "evidence_consistent", "industry_fit"]


def load_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def in_enum(value, allowed):
    return value in allowed


def main():
    en = json.load(open(ENUMS, "r", encoding="utf-8"))
    main_rows = load_jsonl(CASES)
    main_fp = {r.get("fingerprint") for r in main_rows if r.get("fingerprint")}

    review = json.load(open(REVIEW, "r", encoding="utf-8"))
    candidates = review["candidates"]

    seen_fp = set()
    report = []
    summary = {k: 0 for k in CHECK_KEYS}
    ready = 0

    for c in candidates:
        checks = {}
        fails = []

        # 1 枚举合法
        ev = c.get("evidence", {})
        enum_bad = []
        if c.get("assertion_type") not in en["assertion_type"]:
            enum_bad.append("assertion_type=%s" % c.get("assertion_type"))
        if c.get("strength") not in en["strength"]:
            enum_bad.append("strength=%s" % c.get("strength"))
        if ev.get("evidence_class") not in en["evidence_class"]:
            enum_bad.append("evidence_class=%s" % ev.get("evidence_class"))
        if ev.get("relationship") not in en["relationship"]:
            enum_bad.append("relationship=%s" % ev.get("relationship"))
        if c.get("origin") not in en["candidate_origin"]:
            enum_bad.append("origin=%s" % c.get("origin"))
        if c.get("candidate_state") not in en["candidate_state"]:
            enum_bad.append("candidate_state=%s" % c.get("candidate_state"))
        if c.get("status") not in en["case_status"]:
            enum_bad.append("status=%s" % c.get("status"))
        ind_bad = [i for i in c.get("industries", []) if i not in en["industry"]]
        if ind_bad:
            enum_bad.append("industries=%s" % ind_bad)
        checks["enum_valid"] = "pass" if not enum_bad else "fail"
        if enum_bad:
            fails.append("enum_valid: " + "; ".join(enum_bad))

        # 2 指纹去重
        fp = c.get("fingerprint")
        fp_issues = []
        if not fp:
            fp_issues.append("指纹缺失")
        elif fp in main_fp:
            fp_issues.append("与主库指纹重复")
        elif fp in seen_fp:
            fp_issues.append("候选内部指纹重复")
        checks["fingerprint_unique"] = "pass" if not fp_issues else "fail"
        if fp_issues:
            fails.append("fingerprint_unique: " + "; ".join(fp_issues))
        if fp:
            seen_fp.add(fp)

        # 3 可复跑性
        has_probe = bool(c.get("probe"))
        has_fixture = bool(c.get("fixture_ref"))
        if has_probe or has_fixture:
            checks["reproducible"] = "pass"
        else:
            checks["reproducible"] = "fail"
            fails.append("reproducible: 无可执行探针/夹具（静态参照不构成可复跑用例）")

        # 4 证据一致性
        ec = ev.get("evidence_class")
        rel = ev.get("relationship")
        ev_issues = []
        if ec == "third-party" and not ev.get("run_by"):
            ev_issues.append("third-party 未留名 run_by")
        if ec == "third-party" and rel != "external":
            ev_issues.append("third-party 关系应为 external")
        if ec == "self-run" and rel != "internal":
            ev_issues.append("self-run 关系应为 internal")
        if ec == "unspecified" and rel != "unspecified":
            ev_issues.append("unspecified 关系应为 unspecified")
        checks["evidence_consistent"] = "pass" if not ev_issues else "fail"
        if ev_issues:
            fails.append("evidence_consistent: " + "; ".join(ev_issues))

        # 5 行业适配位
        ind = c.get("industries", [])
        fit_issues = []
        if not ind:
            fit_issues.append("行业位为空")
        if not c.get("shared_basis"):
            fit_issues.append("共用依据 shared_basis 为空")
        checks["industry_fit"] = "pass" if not fit_issues else "fail"
        if fit_issues:
            fails.append("industry_fit: " + "; ".join(fit_issues))

        for k in CHECK_KEYS:
            if checks[k] == "pass":
                summary[k] += 1

        ready_flag = not fails
        if ready_flag:
            ready += 1
        report.append({
            "case_id": c["case_id"],
            "origin": c.get("origin"),
            "title": c.get("title"),
            "checks": checks,
            "ready_to_promote": ready_flag,
            "gaps": fails,
        })

    out = {
        "meta": {
            "candidate_total": len(candidates),
            "ready_to_promote": ready,
            "note": "闸内离线预检；ready 仅代表五项判据机械通过，提升进主库仍须 owner 复核。",
        },
        "check_summary": summary,
        "candidates": report,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: 预检 %d 条候选" % len(candidates))
    print("判据通过:", json.dumps(summary, ensure_ascii=False))
    print("机械就绪(待 owner 复核):", ready)
    # 按来源分组缺项概览
    by_origin = {}
    for r in report:
        by_origin.setdefault(r["origin"], []).append(r["ready_to_promote"])
    for o, rs in by_origin.items():
        print("  %s: %d 条, 就绪 %d" % (o, len(rs), sum(rs)))


if __name__ == "__main__":
    main()
