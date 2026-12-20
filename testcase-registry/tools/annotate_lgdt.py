# -*- coding: utf-8 -*-
"""
候选 LGD 测试类建议标注（闸内离线备料）
按断言类型把 lgd_t 建议映射补进 inbox 候选；映射为建议，待一手条款核对。
- other 及证据不足的类别保持空，不强行归一；
- 不挂探针、不填 verdict_expect、不改证据级别；
- lgd_t 取值须落在冻结枚举 lgd_test 内。
纪律：utf-8 显式编码；闸内离线，不触达远端。
"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INBOX = os.path.join(BASE, "inbox")
ENUMS = os.path.join(BASE, "enums.json")
FILES = ["neighbors.jsonl", "competitors.jsonl"]

# 断言类型 -> LGD 测试类建议映射（待一手条款核对，非定论）
LGT = {
    "identity": ["T5-proxy-not-identity", "T3-criterion-under-test"],
    "delegation": ["T3-criterion-under-test"],
    "verifiability": ["T3-criterion-under-test", "T2-exit-code"],
    "record-binding": ["T1-negative-control", "T3-criterion-under-test"],
    "integrity": ["T1-negative-control", "T3-criterion-under-test"],
    "evidence-preservation": ["T1-negative-control", "T3-criterion-under-test"],
    "freshness-age": ["T2-exit-code"],
    "other": [],
}

NOTE_TAG = "lgd_t 为按断言类型的建议映射，待一手条款核对"


def load_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    en = json.load(open(ENUMS, "r", encoding="utf-8"))
    allowed_t = set(en["lgd_test"])
    total = 0
    annotated = 0

    for fn in FILES:
        path = os.path.join(INBOX, fn)
        rows = load_jsonl(path)
        for r in rows:
            total += 1
            at = r.get("assertion_type", "other")
            suggested = LGT.get(at, [])
            unknown = [t for t in suggested if t not in allowed_t]
            if unknown:
                raise ValueError("%s 非法 lgd_test: %s" % (r["case_id"], unknown))
            if suggested:
                r["lgd_t"] = suggested
                notes = str(r.get("notes") or "")
                if NOTE_TAG not in notes:
                    r["notes"] = (notes + "；" + NOTE_TAG).strip("；")
                annotated += 1
            else:
                r["lgd_t"] = []
        write_jsonl(path, rows)

    print("OK: 扫描 %d 条候选，标注 LGD 测试类建议 %d 条" % (total, annotated))


if __name__ == "__main__":
    main()
