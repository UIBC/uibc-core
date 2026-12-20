# -*- coding: utf-8 -*-
"""
候选提升管线：inbox/ 候选 -> 校验 / 指纹去重 / 归类建议 -> exports/inbox-review.json。
不自动并入主库 cases/；提升须复核（闸内 owner/人工），外部证据不转 self-run 通过。
"""
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INBOX_DIR = os.path.join(BASE, "inbox")
EXPORTS_DIR = os.path.join(BASE, "exports")
ENUMS_PATH = os.path.join(BASE, "enums.json")
REG_PATH = os.path.join(EXPORTS_DIR, "registry.json")
REVIEW_PATH = os.path.join(EXPORTS_DIR, "inbox-review.json")

CASE_ID_RE = re.compile(r"^TC-[A-Z0-9]+-[0-9]{3}$")
REQUIRED = ["title", "source", "assertion_type"]

ORIGIN_TO_EVIDENCE = {
    "bench-self-run": ("self-run", "internal"),
    "third-party-run": ("third-party", "external"),
    "competitor": ("unspecified", "unspecified"),
    "regulation-source": ("unspecified", "unspecified"),
    "standard-source": ("unspecified", "unspecified"),
    "other": ("unspecified", "unspecified"),
}


def fingerprint(case):
    src = case.get("source", {})
    probe = case.get("probe") or {}
    raw = "|".join([case.get("case_id", ""), src.get("org", ""), src.get("ref", ""),
                    case.get("assertion_type", ""), case.get("fixture_ref") or "",
                    probe.get("cmd", "")])
    return __import__("hashlib").sha256(raw.encode("utf-8")).hexdigest()[:16]


def main():
    enums = json.load(open(ENUMS_PATH, encoding="utf-8"))
    existing_fp = set()
    if os.path.isfile(REG_PATH):
        reg = json.load(open(REG_PATH, encoding="utf-8"))
        existing_fp = {c["fingerprint"] for c in reg.get("cases", [])}

    os.makedirs(EXPORTS_DIR, exist_ok=True)
    candidates = []
    errors = []
    seen_fp = set()

    if os.path.isdir(INBOX_DIR):
        for name in sorted(os.listdir(INBOX_DIR)):
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(INBOX_DIR, name)
            for ln, line in enumerate(open(path, encoding="utf-8"), 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    c = json.loads(line)
                except json.JSONDecodeError as e:
                    errors.append(f"{name}:{ln} 解析失败: {e}")
                    continue
                fp = fingerprint(c)
                state = "new"
                notes = []

                for key in REQUIRED:
                    if key not in c:
                        errors.append(f"{name}:{ln} 缺必填 {key}")

                if c.get("source", {}).get("org") not in enums["source_org"]:
                    notes.append("source.org 未登记，待归类")
                if c.get("assertion_type") not in enums["assertion_type"]:
                    notes.append("assertion_type 未登记，待归类")
                if not c.get("industries"):
                    notes.append("industries 缺失，待归类")
                elif any(i not in enums["industry"] for i in c["industries"]):
                    notes.append("industry 取值未登记，待归类")

                if fp in existing_fp or fp in seen_fp:
                    state = "duplicate"
                    notes.append("指纹与主库/已有候选重复，合并备注不新增")
                elif c.get("candidate_state") in ("needs-classification", "promoted", "rejected"):
                    state = c["candidate_state"]
                elif notes:
                    state = "needs-classification"
                else:
                    state = "new"

                origin = c.get("origin", "other")
                ev_class, rel = ORIGIN_TO_EVIDENCE.get(origin, ("unspecified", "unspecified"))
                ev = c.setdefault("evidence", {})
                ev.setdefault("evidence_class", ev_class)
                ev.setdefault("relationship", rel)
                if origin == "third-party-run" and not c.get("discovered_by"):
                    errors.append(f"{name}:{ln} external 候选须留 discovered_by")

                c["fingerprint"] = fp
                c["candidate_state"] = state
                c["review_notes"] = notes
                candidates.append(c)
                seen_fp.add(fp)

    if errors:
        print("候选校验问题：")
        for e in errors:
            print(" -", e)

    counts = {}
    for c in candidates:
        counts[c["candidate_state"]] = counts.get(c["candidate_state"], 0) + 1

    review = {
        "meta": {"count": len(candidates), "counts": counts,
                 "note": "候选未提升进主库；复核通过后写入 cases/。外部证据不得记为 self-run。"},
        "candidates": candidates,
    }
    with open(REVIEW_PATH, "w", encoding="utf-8") as f:
        json.dump(review, f, ensure_ascii=False, indent=2)

    eligible = [c["case_id"] for c in candidates if c["candidate_state"] == "new"]
    print(f"候选 {len(candidates)} 条：{counts}")
    print(f"待复核可提升: {len(eligible)} 条 -> {REVIEW_PATH}")
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
