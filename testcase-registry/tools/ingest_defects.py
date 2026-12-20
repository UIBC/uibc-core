# -*- coding: utf-8 -*-
"""缺陷/回归库摄入：failure_corpus 缺陷 + coverage ledger 覆盖台账。
只读本地 JSON；回归绑定占位待回填；UNTESTED 不改判 EXERCISED。
"""
import glob, hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(r"D:\Workbuddy\uibc-core-clean")
OUT_DIR = ROOT / "defects"


def fp(rec, key):
    return hashlib.sha256(f"{rec[key]}".encode("utf-8")).hexdigest()[:16]


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 历史缺陷
    defects = []
    files = sorted(glob.glob(str(SRC / "failure_corpus" / "*.json")))
    for i, p in enumerate(files, 1):
        f = json.load(open(p, encoding="utf-8"))
        defects.append({
            "defect_id": f"DEF-{i:03d}",
            "source_id": f.get("id"),
            "date": f.get("date"),
            "category": f.get("category", "process"),
            "summary": f.get("summary", ""),
            "root_cause": f.get("root_cause", ""),
            "detection": f.get("detection", ""),
            "fix": f.get("fix", ""),
            "lesson": f.get("lesson", ""),
            "fixture_ref": f.get("fixture_ref"),
            "linked_cases": [],
            "regression_tests": [],
            "status": "fixed",
        })
    for r in defects:
        r["fingerprint"] = fp(r, "source_id")

    # 覆盖台账
    led_path = SRC / "coverage" / "ledger.uibc-core.json"
    coverage = []
    if led_path.exists():
        led = json.load(open(led_path, encoding="utf-8"))
        for i, e in enumerate(led.get("entries", []), 1):
            coverage.append({
                "cov_id": f"COV-{i:03d}",
                "check_id": e.get("id"),
                "kind": e.get("kind", "CHECK"),
                "statement": e.get("statement", ""),
                "status": e.get("status", "UNTESTED"),
                "tests": e.get("tests", []),
                "evidence": e.get("evidence", []),
                "owner": e.get("owner"),
                "review_by": e.get("review_by"),
                "reason": e.get("reason"),
            })
    for r in coverage:
        r["fingerprint"] = fp(r, "check_id")

    with open(OUT_DIR / "defects.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in defects:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(OUT_DIR / "coverage.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in coverage:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    from collections import Counter
    print(f"OK: 缺陷 {len(defects)} 条 -> defects/defects.jsonl")
    print("类别:", dict(Counter(r["category"] for r in defects)))
    print(f"OK: 覆盖 {len(coverage)} 条 -> defects/coverage.jsonl")
    print("状态:", dict(Counter(r["status"] for r in coverage)))


if __name__ == "__main__":
    main()
