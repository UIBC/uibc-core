# -*- coding: utf-8 -*-
"""互链绑定：用例↔标准族（按 URL）、失败码↔预言机（按 S 码）。
只做可复算的真实对应；语义对应需人工复核的不猜配。幂等可重跑。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "cases" / "local-core.jsonl"
STDS = ROOT / "standards" / "standards.jsonl"
CODES = ROOT / "codes" / "codes.jsonl"
ORAC = ROOT / "oracle" / "oracle.jsonl"


def read(p):
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def write(p, rows):
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def main():
    cases = read(CASES)
    stds = read(STDS)
    codes = read(CODES)
    orac = read(ORAC)

    # 1) 用例 ↔ 标准族：按一手 URL 对齐
    std_by_url = {s["url"]: s for s in stds if s.get("url")}
    for s in stds:
        s["linked_cases"] = []
    bound_std = 0
    for c in cases:
        links = c.setdefault("links", {})
        links.setdefault("std_id", None)
        url = c.get("source", {}).get("url")
        if url and url in std_by_url:
            s = std_by_url[url]
            links["std_id"] = s["std_id"]
            if c["case_id"] not in s["linked_cases"]:
                s["linked_cases"].append(c["case_id"])
            bound_std += 1

    # 2) 失败码 ↔ 预言机：ground check 与我方检查码 S 族对齐
    code_by_id = {x["code"]: x for x in codes if x["family"] == "ours-check"}
    for x in codes:
        x.setdefault("linked_oracle", [])
    bound_oracle = 0
    for o in orac:
        for g in o.get("grounds", []):
            chk = g.get("check")
            if chk in code_by_id:
                x = code_by_id[chk]
                g["code_id"] = x["code_id"]
                if o["oracle_id"] not in x["linked_oracle"]:
                    x["linked_oracle"].append(o["oracle_id"])
                bound_oracle += 1

    # 判词空缺归类台账：不凑判词，如实标注处置类别
    # 无探针的 CW 条款经边界复核，均为记录层验包器不承担的工程/风险/QMS/身份映射活动，
    # 属 gap-out-of-scope，而非"待补验包探针"；不挂未核实的探针命令。
    buckets = {"verdict-pending": [], "gap-out-of-scope": [],
               "lifecycle-only": [], "gap-assertion": []}
    for c in cases:
        cid = c["case_id"]
        if c.get("verdict_expect"):
            continue
        pref = cid.split("-")[1]
        if pref == "CW":
            if c.get("probe"):
                buckets["verdict-pending"].append(cid)
            else:
                buckets["gap-out-of-scope"].append(cid)
                note = ("记录层边界外：制造商/部署者 QMS 或工程风险分析活动，验包器不承担探针；"
                        "不构成我方能力覆盖，也不挂未核实命令。")
                if note not in (c.get("notes") or ""):
                    c["notes"] = (str(c.get("notes") or "") + "；" + note).strip("；")
        elif pref == "VEC":
            buckets["lifecycle-only"].append(cid)
        elif pref == "FIX":
            buckets["gap-assertion"].append(cid)

    write(CASES, cases)
    write(STDS, stds)
    write(CODES, codes)
    write(ORAC, orac)

    no_std = [c["case_id"] for c in cases if not c["links"].get("std_id")]
    exports = ROOT / "exports"
    exports.mkdir(exist_ok=True)
    (exports / "bind-status.json").write_text(
        json.dumps({"bound_std": bound_std, "bound_oracle": bound_oracle,
                    "vacant": {k: len(v) for k, v in buckets.items()},
                    "vacant_detail": buckets}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    print(f"OK: 用例-标准族绑定 {bound_std} 条")
    print(f"OK: 失败码-预言机绑定 {bound_oracle} 处")
    print(f"空缺归类: { {k: len(v) for k, v in buckets.items()} }")
    print(f"未绑标准族 {len(no_std)} 条（内部/向量/夹具，无外部标准 URL）")


if __name__ == "__main__":
    main()
