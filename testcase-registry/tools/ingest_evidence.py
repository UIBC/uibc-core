# -*- coding: utf-8 -*-
"""证据/回执库索引摄入：扫描受控仓证据目录，登记类型/路径/文件数/有效性。
只读索引，不复制原件、不改证据文件；有效性状态按源 README 口径如实标注。
"""
import hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(r"D:\Workbuddy\uibc-core-clean")
OUT = ROOT / "evidence" / "evidence-index.jsonl"

# (目录, kind, status, evidence_class, boundary)
GROUPS = [
    ("audit", "audit-record", "unverified", "self-run",
     "审计记录与复跑套件；含锚注册表、撤销流、Profile 一致性、版本门、测试台账等，待第三方复核前记自跑。"),
    ("translog", "translog", "unverified", "self-run",
     "透明日志检查点与 journal：逐条摘要与序号；只记录本侧写入，不构成外部已观察证据。"),
    ("anchors", "anchor-registry", "unverified", "self-run",
     "签名/锚注册表与公开草稿摘要；链头外部观察与 pin 机制待复核。"),
    ("timestamps", "timestamp-ots", "retired", "unspecified",
     "历史 OTS 留档：四判据不构成有效时间锚，已停用，禁止对外引用为存证；仅审计留痕。"),
]


def fp(rec):
    return hashlib.sha256(f"{rec['evidence_id']}|{rec['location']}".encode("utf-8")).hexdigest()[:16]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, (dirname, kind, status, ev_class, boundary) in enumerate(GROUPS, 1):
        p = SRC / dirname
        if p.exists():
            files = sorted(x.name for x in p.rglob("*") if x.is_file())
            count = len(files)
            sample = files[:6]
        else:
            count, sample = 0, []
        rows.append({
            "evidence_id": f"EVD-{i:03d}",
            "kind": kind,
            "location": f"uibc-core-clean/{dirname}",
            "file_count": count,
            "sample": sample,
            "status": status,
            "evidence_class": ev_class,
            "boundary": boundary,
            "links": {"case_id": [], "oracle_id": [], "code": []},
        })
    for r in rows:
        r["fingerprint"] = fp(r)

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    total = sum(r["file_count"] for r in rows)
    print(f"OK: {len(rows)} 类证据索引 -> {OUT}（原件文件合计 {total}）")
    for r in rows:
        print(f"  {r['kind']:<18} {r['status']:<11} {r['file_count']} 文件")


if __name__ == "__main__":
    main()
