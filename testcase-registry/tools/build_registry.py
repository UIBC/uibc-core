# -*- coding: utf-8 -*-
"""
testcase-registry-offline 聚合脚本
读取 cases/*.jsonl（一行一条用例），校验枚举/必填/编号，
生成 exports/registry.json、exports/cases.csv，并写 MANIFEST.sha256。
纪律：utf-8 显式编码；闸内离线，不触达远端。
"""
import csv
import hashlib
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES_DIR = os.path.join(BASE, "cases")
EXPORTS_DIR = os.path.join(BASE, "exports")
ENUMS_PATH = os.path.join(BASE, "enums.json")
CASE_ID_RE = re.compile(r"^TC-[A-Z0-9]+-[0-9]{3}$")

REQUIRED = ["case_id", "title", "source", "industries", "assertion_type", "strength", "evidence", "status"]


def load_enums():
    with open(ENUMS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def fingerprint(case):
    src = case.get("source", {})
    probe = case.get("probe") or {}
    raw = "|".join([
        case.get("case_id", ""), src.get("org", ""), src.get("ref", ""),
        case.get("assertion_type", ""), case.get("fixture_ref") or "",
        probe.get("cmd", ""),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def validate(case, enums, errors):
    cid = case.get("case_id", "")
    if not CASE_ID_RE.match(cid):
        errors.append(f"{cid}: case_id 不符合 TC-XXXX-001 格式")
    for key in REQUIRED:
        if key not in case:
            errors.append(f"{cid}: 缺必填字段 {key}")
    src = case.get("source", {})
    if src.get("org") and src["org"] not in enums["source_org"]:
        errors.append(f"{cid}: 未知 source_org={src['org']}")
    for ind in case.get("industries", []):
        if ind not in enums["industry"]:
            errors.append(f"{cid}: 未知 industry={ind}")
    if case.get("assertion_type") not in enums["assertion_type"]:
        errors.append(f"{cid}: 未知 assertion_type")
    if case.get("strength") not in enums["strength"]:
        errors.append(f"{cid}: 未知 strength")
    if case.get("lifecycle_state") and case["lifecycle_state"] not in enums["lifecycle_state"]:
        errors.append(f"{cid}: 未知 lifecycle_state={case['lifecycle_state']}")
    ev = case.get("evidence", {})
    if ev.get("evidence_class") and ev["evidence_class"] not in enums["evidence_class"]:
        errors.append(f"{cid}: 未知 evidence_class")
    if ev.get("relationship") and ev["relationship"] not in enums["relationship"]:
        errors.append(f"{cid}: 未知 relationship")
    for t in case.get("lgd_t", []):
        if t not in enums["lgd_test"]:
            errors.append(f"{cid}: 未知 lgd_test={t}")
    cap = case.get("capability", {}) or {}
    for dim, val in cap.items():
        if dim not in enums["capability_dim"]:
            errors.append(f"{cid}: 未知 capability_dim={dim}")
        if val and val.get("state") not in enums["capability_state"]:
            errors.append(f"{cid}: 未知 capability_state={dim}={val.get('state')}")
    if case.get("shared") and not case.get("shared_basis"):
        errors.append(f"{cid}: shared=true 必须写 shared_basis")


def main():
    enums = load_enums()
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    cases = []
    errors = []
    seen_ids = set()
    if os.path.isdir(CASES_DIR):
        for name in sorted(os.listdir(CASES_DIR)):
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(CASES_DIR, name)
            with open(path, "r", encoding="utf-8") as f:
                for ln, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        case = json.loads(line)
                    except json.JSONDecodeError as e:
                        errors.append(f"{name}:{ln} JSON 解析失败: {e}")
                        continue
                    if case.get("case_id") in seen_ids:
                        errors.append(f"{name}:{ln} 重复 case_id={case.get('case_id')}")
                    seen_ids.add(case.get("case_id"))
                    validate(case, enums, errors)
                    case["fingerprint"] = fingerprint(case)
                    cases.append(case)

    if errors:
        print("校验未通过：")
        for e in errors:
            print(" -", e)
        sys.exit(1)

    def load_jsonl(rel):
        p = os.path.join(BASE, rel)
        out = []
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        out.append(json.loads(line))
        return out

    probes = load_jsonl(os.path.join("probes", "probes.jsonl"))
    oracle = load_jsonl(os.path.join("oracle", "oracle.jsonl"))
    codes = load_jsonl(os.path.join("codes", "codes.jsonl"))
    evidence = load_jsonl(os.path.join("evidence", "evidence-index.jsonl"))
    standards = load_jsonl(os.path.join("standards", "standards.jsonl"))
    adapters = load_jsonl(os.path.join("adapters", "adapters.jsonl"))
    environments = load_jsonl(os.path.join("environments", "environments.jsonl"))
    defects = load_jsonl(os.path.join("defects", "defects.jsonl"))
    coverage = load_jsonl(os.path.join("defects", "coverage.jsonl"))
    terms = load_jsonl(os.path.join("ontology", "terms.jsonl"))
    edges = load_jsonl(os.path.join("ontology", "state-machine.jsonl"))

    registry = {
        "schema_version": enums["schema_version"],
        "meta": {
            "generated_at": None,
            "count": len(cases),
            "probes_count": len(probes),
            "oracle_count": len(oracle),
            "codes_count": len(codes),
            "evidence_count": len(evidence),
            "standards_count": len(standards),
            "adapters_count": len(adapters),
            "environments_count": len(environments),
            "defects_count": len(defects),
            "coverage_count": len(coverage),
            "terms_count": len(terms),
            "edges_count": len(edges),
            "note": "闸内离线备料；结论未获第三方复核前为 self-attested。",
        },
        "cases": cases,
    }
    json_path = os.path.join(EXPORTS_DIR, "registry.json")
    with open(json_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(registry, f, ensure_ascii=False, indent=2)

    for label, rows in (("probes", probes), ("oracle", oracle),
                        ("codes", codes), ("evidence", evidence),
                        ("standards", standards), ("adapters", adapters),
                        ("environments", environments),
                        ("defects", defects), ("coverage", coverage),
                        ("terms", terms), ("edges", edges)):
        if label == "standards" and not os.path.isfile(
                os.path.join(BASE, "standards", "standards.jsonl")):
            # The snapshot deliberately does not carry the unverified standards
            # catalogue. Do not recreate an empty export for it on rebuild.
            continue
        with open(os.path.join(EXPORTS_DIR, f"{label}.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"count": len(rows), label: rows}, f, ensure_ascii=False, indent=2)

    cols = ["case_id", "title", "source_org", "source_ref", "industries", "shared",
            "assertion_type", "lgd_t", "verdict_expect", "lifecycle_state", "strength",
            "ai_autonomy", "pluggable", "regulation_fit", "ai_friendly", "ecosystem_self_run",
            "evidence_class", "status", "fixture_ref", "fingerprint"]
    csv_path = os.path.join(EXPORTS_DIR, "cases.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for c in cases:
            cap = c.get("capability", {}) or {}
            def st(d):
                return (cap.get(d) or {}).get("state", "")
            src = c.get("source", {})
            ev = c.get("evidence", {})
            w.writerow([
                c.get("case_id", ""), c.get("title", ""),
                src.get("org", ""), src.get("ref", ""),
                ";".join(c.get("industries", [])), c.get("shared", False),
                c.get("assertion_type", ""), ";".join(c.get("lgd_t", [])),
                c.get("verdict_expect", ""), c.get("lifecycle_state", ""), c.get("strength", ""),
                st("ai_autonomy"), st("pluggable"), st("regulation_fit"),
                st("ai_friendly"), st("ecosystem_self_run"),
                ev.get("evidence_class", ""), c.get("status", ""),
                c.get("fixture_ref", ""), c.get("fingerprint", ""),
            ])

    # 哈希清单：对 exports 产物算 sha256
    manifest_path = os.path.join(BASE, "MANIFEST.sha256")
    lines = []
    for name in sorted(os.listdir(EXPORTS_DIR)):
        p = os.path.join(EXPORTS_DIR, name)
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        lines.append(f"{h}  exports/{name}")
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    print(f"OK: {len(cases)} 条用例 -> exports/registry.json, exports/cases.csv")
    print(f"MANIFEST: {manifest_path}")


if __name__ == "__main__":
    main()
