# -*- coding: utf-8 -*-
"""
全库一致性总检（闸内离线收口自检）
检查：悬空引用、指纹唯一、枚举合法、双向一致、计数现读。
只出审计报告，不回填、不改任何状态；error 须清零，warning 为待互链/空指纹记录。
纪律：utf-8 显式编码；闸内离线，不触达远端。
"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_jsonl(path):
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    en = json.load(open(os.path.join(BASE, "enums.json"), encoding="utf-8"))
    cases = load_jsonl(os.path.join(BASE, "cases", "local-core.jsonl"))
    stds = load_jsonl(os.path.join(BASE, "standards", "standards.jsonl"))
    codes = load_jsonl(os.path.join(BASE, "codes", "codes.jsonl"))
    oracles = load_jsonl(os.path.join(BASE, "oracle", "oracle.jsonl"))
    defects = load_jsonl(os.path.join(BASE, "defects", "defects.jsonl"))
    probes = load_jsonl(os.path.join(BASE, "probes", "probes.jsonl"))
    evidence = load_jsonl(os.path.join(BASE, "evidence", "evidence-index.jsonl"))
    review_path = os.path.join(BASE, "exports", "inbox-review.json")
    review = json.load(open(review_path, encoding="utf-8")) if os.path.isfile(review_path) else {"candidates": []}
    candidates = review["candidates"]

    case_ids = {c["case_id"] for c in cases}
    std_ids = {s["std_id"] for s in stds}
    code_ids = {c["code_id"] for c in codes}
    oracle_ids = {o["oracle_id"] for o in oracles}
    defect_ids = {d["defect_id"] for d in defects}
    probe_ids = {p["probe_id"] for p in probes}

    errors, warnings = [], []

    # 1. 悬空引用
    # 标准库未并入本快照时（stds 为空），std_id 指向记为待并入提示（warning），不计错误。
    stds_missing = len(stds) == 0
    for c in cases:
        sid = c.get("links", {}).get("std_id")
        if sid and sid not in std_ids:
            if stds_missing:
                warnings.append(f"标准库未并入，std_id 待挂接: {c['case_id']} -> {sid}")
            else:
                errors.append(f"悬空 std_id: {c['case_id']} -> {sid}")
    for s in stds:
        for cid in s.get("linked_cases", []):
            if cid not in case_ids:
                errors.append(f"悬空 linked_case: {s['std_id']} -> {cid}")
    for c in codes:
        los = c.get("linked_oracle") or []
        if isinstance(los, str):
            los = [los]
        for oid in los:
            if oid not in oracle_ids:
                errors.append(f"悬空 linked_oracle: {c['code_id']} -> {oid}")
    for o in oracles:
        for cid in o.get("linked_case_id", []):
            if cid not in case_ids:
                errors.append(f"悬空 oracle linked_case: {o['oracle_id']} -> {cid}")
    for d in defects:
        for cid in d.get("linked_cases", []):
            if cid not in case_ids:
                errors.append(f"悬空 defect linked_case: {d['defect_id']} -> {cid}")

    # 2. 指纹唯一（主库内、候选内、交叉不撞；空指纹单列 warning）
    def fp_check(rows, label):
        seen, dup = {}, []
        for r in rows:
            fp = r.get("fingerprint")
            if not fp:
                warnings.append(f"{label} 空指纹: {r.get('case_id')}")
                continue
            if fp in seen:
                dup.append((r.get("case_id"), seen[fp], fp))
            else:
                seen[fp] = r.get("case_id")
        for a, b, fp in dup:
            errors.append(f"{label} 指纹重复: {a} / {b} ({fp})")
        return set(seen)

    case_fp = fp_check(cases, "主库")
    cand_fp = fp_check(candidates, "候选")
    cross = case_fp & cand_fp
    for fp in cross:
        errors.append(f"主库/候选指纹交叉重复: {fp}")

    # 3. 枚举合法
    def enum_check(rows, label):
        for r in rows:
            if r.get("assertion_type") and r["assertion_type"] not in en["assertion_type"]:
                errors.append(f"{label} 非法 assertion_type: {r['case_id']}={r['assertion_type']}")
            if r.get("strength") and r["strength"] not in en["strength"]:
                errors.append(f"{label} 非法 strength: {r['case_id']}={r['strength']}")
            ev = r.get("evidence", {})
            if ev.get("evidence_class") and ev["evidence_class"] not in en["evidence_class"]:
                errors.append(f"{label} 非法 evidence_class: {r['case_id']}")
            if ev.get("relationship") and ev["relationship"] not in en["relationship"]:
                errors.append(f"{label} 非法 relationship: {r['case_id']}")
            for i in r.get("industries", []):
                if i not in en["industry"]:
                    errors.append(f"{label} 非法 industry: {r['case_id']}={i}")
            for t in r.get("lgd_t", []):
                if t not in en["lgd_test"]:
                    errors.append(f"{label} 非法 lgd_test: {r['case_id']}={t}")
            cap = r.get("capability", {})
            for dim, v in cap.items():
                if isinstance(v, dict) and v.get("state") and v["state"] not in en["capability_state"]:
                    errors.append(f"{label} 非法 capability state: {r['case_id']}/{dim}={v['state']}")

    enum_check(cases, "主库")
    enum_check(candidates, "候选")
    for c in candidates:
        if c.get("origin") and c["origin"] not in en["candidate_origin"]:
            errors.append(f"候选非法 origin: {c['case_id']}={c['origin']}")
        if c.get("candidate_state") and c["candidate_state"] not in en["candidate_state"]:
            errors.append(f"候选非法 candidate_state: {c['case_id']}")

    # 4. 双向一致
    case_to_std = sum(1 for c in cases if c.get("links", {}).get("std_id"))
    std_to_case = sum(len(s.get("linked_cases", [])) for s in stds)
    if not stds_missing and case_to_std != std_to_case:
        errors.append(f"用例↔标准双向不对称: 用例侧 {case_to_std} / 标准侧 {std_to_case}")
    code_oracle_rel = 0
    code_oracle_set = set()
    for c in codes:
        los = c.get("linked_oracle") or []
        if isinstance(los, str):
            los = [los]
        code_oracle_rel += len(los)
        code_oracle_set.update(los)
    oracle_grounds = [o for o in oracles if o.get("grounds")]
    oracle_grounded_set = {o["oracle_id"] for o in oracle_grounds}
    if code_oracle_set != oracle_grounded_set:
        errors.append(f"失败码↔预言机双向不对称: 码侧 {sorted(code_oracle_set)} / 预言机侧 {sorted(oracle_grounded_set)}")
    # 内容重复（除 case_id/fingerprint 外相同），上游录入待回源核对
    content_groups = {}
    for c in cases:
        blob = json.dumps({k: v for k, v in c.items() if k not in ("case_id", "fingerprint")},
                           ensure_ascii=False, sort_keys=True)
        content_groups.setdefault(blob, []).append(c["case_id"])
    for cids in content_groups.values():
        if len(cids) > 1:
            warnings.append(f"内容重复待回源核对: {cids}")

    # 5. 计数现读
    registry = json.load(open(os.path.join(BASE, "exports", "registry.json"), encoding="utf-8"))
    if registry["meta"]["count"] != len(cases):
        errors.append(f"registry meta.count {registry['meta']['count']} != 实读 {len(cases)}")

    report = {
        "meta": {
            "cases": len(cases), "candidates": len(candidates),
            "standards": len(stds), "codes": len(codes), "oracles": len(oracles),
            "defects": len(defects), "probes": len(probes), "evidence": len(evidence),
            "error_count": len(errors), "warning_count": len(warnings),
        },
        "errors": errors,
        "warnings": warnings,
        "checks": {
            "std_binding_two_way": {"case_side": case_to_std, "std_side": std_to_case},
            "code_oracle": {"relations": code_oracle_rel, "code_side": len(code_oracle_set), "oracle_grounds": len(oracle_grounds)},
        },
    }
    out = os.path.join(BASE, "exports", "consistency-audit.json")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("OK: 总检完成 错误 %d / 警告 %d" % (len(errors), len(warnings)))
    if errors:
        print("ERRORS:")
        for e in errors:
            print("  -", e)
    if warnings:
        print("WARNINGS (前 10):")
        for w in warnings[:10]:
            print("  -", w)


if __name__ == "__main__":
    main()
