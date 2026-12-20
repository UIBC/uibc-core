# -*- coding: utf-8 -*-
"""
五能力维度离线复核脚本
按可核验信号（是否有可执行探针 probe、是否绑定标准族 std_id、是否记录层边界外）
重算 capability 五维 state。保守就低，内部 self-attested 差距标注，
不构成对外能力评级，不使用“超越/领先/排名”等主张。
纪律：utf-8 显式编码；闸内离线，不触达远端；不改 verdict/evidence/links。
"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(BASE, "cases", "local-core.jsonl")
BIND = os.path.join(BASE, "exports", "bind-status.json")


def load_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def oos_set():
    if os.path.exists(BIND):
        with open(BIND, "r", encoding="utf-8") as f:
            d = json.load(f)
        return set(d.get("vacant_detail", {}).get("gap-out-of-scope", []))
    return set()


def recalc(c, oos):
    cid = c["case_id"]
    has_probe = bool(c.get("probe"))
    has_std = bool(c.get("links", {}).get("std_id"))
    is_oos = cid in oos
    cap = c.setdefault("capability", {})

    cap["ai_friendly"] = {
        "state": "covered",
        "note": "JSONL 机读、字段与断言指纹稳定，AI 可直接解析。",
    }
    cap["pluggable"] = {
        "state": "covered",
        "note": "断言/探针/夹具按目录独立挂载，可单独替换不改主体。",
    }

    if is_oos:
        reg, reg_note = "not-applicable", "记录层边界外条款（QMS/工程风险活动），法规适配不由本库验包器承担。"
    elif has_std:
        reg, reg_note = "covered", "已映射到具体法规/标准条款（std_id 绑定）。"
    else:
        reg, reg_note = "partial", "结构可映射法规标准，标准条款尚未挂接。"
    cap["regulation_fit"] = {"state": reg, "note": reg_note}

    if is_oos:
        au, au_note = "not-applicable", "边界外条款，不纳入 AI 自主调用断言。"
    elif has_probe:
        au, au_note = "partial", "有可执行探针供 AI 调用；判词待复跑，边界仍需人工解读。"
    else:
        au, au_note = "gap", "无自主可调用断言，AI 尚不能直接消费，需人工解读。"
    cap["ai_autonomy"] = {"state": au, "note": au_note}

    if is_oos:
        es, es_note = "not-applicable", "边界外条款，不纳入流水线自动触发。"
    elif has_probe:
        es, es_note = "partial", "可命令行复跑；尚未纳入流水线/定时任务自动触发复算。"
    else:
        es, es_note = "gap", "未纳入自动触发与复算，需人工介入执行。"
    cap["ecosystem_self_run"] = {"state": es, "note": es_note}


def main():
    oos = oos_set()
    rows = load_jsonl(CASES)
    for c in rows:
        recalc(c, oos)
    write_jsonl(CASES, rows)

    # 汇总分布（现读，不手编）
    dist = {}
    for dim in ("ai_friendly", "pluggable", "regulation_fit", "ai_autonomy", "ecosystem_self_run"):
        dist[dim] = {}
        for c in rows:
            st = c["capability"][dim]["state"]
            dist[dim][st] = dist[dim].get(st, 0) + 1
    print("OK: 复核 %d 条用例五维能力" % len(rows))
    print(json.dumps(dist, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
