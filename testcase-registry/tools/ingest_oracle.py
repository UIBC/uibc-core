# -*- coding: utf-8 -*-
"""预言机/期望值库摄入：从 conformance/oracle 的 expected.json + grounds.json 抽取钉版用例。
只读梳理，不执行校验器、不改源包。
"""
import hashlib, json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(r"D:\Workbuddy\uibc-core-clean\conformance\oracle")
OUT = ROOT / "oracle" / "oracle.jsonl"


def fp(rec):
    return hashlib.sha256(f"{rec['oracle_id']}|{rec['case']}".encode("utf-8")).hexdigest()[:16]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    exp = json.load(open(SRC / "expected.json", encoding="utf-8"))
    gr = json.load(open(SRC / "grounds.json", encoding="utf-8"))
    grounds_by_case = {}
    for g in gr["cases"]:
        grounds_by_case.setdefault(g["case"], []).append(
            {"check": g["check"], "basis": g.get("basis", "unspecified")})

    rows, missing = [], []
    for i, c in enumerate(exp["cases"], 1):
        case = c["case"]
        pkg = SRC / "cases" / case
        if not pkg.exists():
            missing.append(str(pkg))
        pkg_files = sorted(p.name for p in pkg.iterdir()) if pkg.exists() else []
        rows.append({
            "oracle_id": f"ORC-{i:03d}",
            "case": case,
            "kind": c.get("kind", "unspecified"),
            "mode": c.get("mode", "unspecified"),
            "expected_verdict": c.get("expected_verdict", "unspecified"),
            "expected_first_fail": c.get("expected_first_fail"),
            "grounds": grounds_by_case.get(case, []),
            "fixture_ref": f"conformance/oracle/cases/{case}",
            "fixture_files": pkg_files,
            "reproducibility": {"clock": "unspecified", "seed": "unspecified",
                                "note": "钉版包本地复跑条件待在库内补记"},
            "evidence": {"class": "self-run",
                         "note": "作者包内钉版用例，未由第三方独立复跑"},
            "linked_case_id": [],
            "status": "draft",
        })
    for r in rows:
        r["fingerprint"] = fp(r)

    from collections import Counter
    verd = Counter(r["expected_verdict"] for r in rows)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"OK: {len(rows)} 条预言机 -> {OUT}")
    print("判词分布:", dict(verd))
    if missing:
        print("WARN 包缺失:", *missing, sep="\n  ")


if __name__ == "__main__":
    main()
