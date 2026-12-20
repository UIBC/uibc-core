# -*- coding: utf-8 -*-
"""标准元数据库摄入：从主库 crosswalk 条款行与邻紧候选按标准族去重归集。
只读本地 JSONL；可达性未一手 fetch 前一律 unverified，不写对齐/兼容结论。
"""
import hashlib, json
from pathlib import Path
from collections import OrderedDict

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "cases" / "local-core.jsonl"
NEIGHBORS = ROOT / "inbox" / "neighbors.jsonl"
OUT = ROOT / "standards" / "standards.jsonl"


def family_key(src):
    return src.get("url") or f"{src.get('org','')}::{src.get('ref','')}"


def merge(store, entry, origin, title):
    key = family_key(entry["source"])
    if key not in store:
        store[key] = {
            "org": entry["source"].get("org", "OTHER"),
            "title": title,
            "url": entry["source"].get("url"),
            "version": entry["source"].get("version"),
            "source_date": entry["source"].get("source_date"),
            "source_sha256": entry["source"].get("source_sha256"),
            "clauses": [],
            "industries": [],
            "origins": [],
        }
    rec = store[key]
    ref = entry["source"].get("ref")
    if ref and ref not in rec["clauses"]:
        rec["clauses"].append(ref)
    for ind in entry.get("industries", []):
        if ind not in rec["industries"]:
            rec["industries"].append(ind)
    if origin not in rec["origins"]:
        rec["origins"].append(origin)
    if not rec["version"] and entry["source"].get("version"):
        rec["version"] = entry["source"]["version"]


def read_jsonl(p):
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    store = OrderedDict()

    for c in read_jsonl(CASES):
        if c.get("case_id", "").startswith("TC-CW"):
            merge(store, c, "local-crosswalk", c.get("title") or c["source"].get("ref", ""))

    for c in read_jsonl(NEIGHBORS):
        merge(store, c, "candidate-neighbor", c.get("title", ""))

    rows = []
    for i, (key, rec) in enumerate(store.items(), 1):
        rows.append({
            "std_id": f"STD-{i:03d}",
            "org": rec["org"],
            "title": rec["title"],
            "url": rec["url"],
            "version": rec["version"],
            "source_date": rec["source_date"],
            "source_sha256": rec["source_sha256"],
            "clauses": rec["clauses"],
            "clause_count": len(rec["clauses"]),
            "industries": rec["industries"],
            "reachability": "unverified",
            "origin": "/".join(rec["origins"]),
            "status": "gap",
        })

    for r in rows:
        r["fingerprint"] = hashlib.sha256(
            f"{r['std_id']}|{r['url'] or r['title']}".encode("utf-8")).hexdigest()[:16]

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    from collections import Counter
    org = Counter(r["org"] for r in rows)
    print(f"OK: {len(rows)} 个标准族 -> {OUT}")
    print("来源分布:", dict(org))


if __name__ == "__main__":
    main()
