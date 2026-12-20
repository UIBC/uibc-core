# -*- coding: utf-8 -*-
"""术语/本体库摄入：七态状态机 + 判词/核心概念定义。
只读导入源模块；定义取自 docstring/枚举，不另造同义词；行业术语映射待补。
"""
import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(r"D:\Workbuddy\uibc-core-clean")
sys.path.insert(0, str(SRC))

import uibc_core.interop_result as ir  # noqa: E402
import uibc_core.trust_state as ts  # noqa: E402

OUT = ROOT / "ontology"

STATE_DEF = {
    "VERIFIED": "evidence was sufficient and nothing contradicted it",
    "INVALID": "evidence was sufficient and something contradicted it",
    "REVOKED": "the subject's authority was withdrawn before this decision",
    "EXPIRED": "the credential / attestation was outside its validity window",
    "INCONCLUSIVE": "not enough evidence to decide either way",
    "UNSUPPORTED": "this build has no rule for that method / credential type",
    "UNRESOLVED": "the method is supported, but the registry did not answer",
}

VERDICT_DEF = {
    "PASS": "断言通过；有证据支撑且无矛盾。",
    "FAIL": "断言未通过；证据足以说明存在矛盾。",
    "INCONCLUSIVE": "证据不足以判定通过或失败；含畸形/不可评估输入。",
    "SKIP": "用例按约定跳过；不计入覆盖结论。",
}

CONCEPT_DEF = {
    "probe": "可执行检查脚本的元数据：命令形态、预期、判据族、退出码与边界。",
    "oracle": "钉版期望值：输入夹具包 + 预期判词 + 预期首失败码 + 依据。",
    "fixture": "复现用例的正/反/场景夹具。",
    "vector": "边界值、等价类、时序、法定人数、纳入证明向量。",
    "anchor": "外部观察到的锚（签名注册表/透明日志/DOI/SWH 等）。",
    "translog": "透明日志检查点与逐条摘要、序号。",
    "seal": "所有者密钥对当前内容的签名封印；无秘密的完整性检查不能识别自洽伪造。",
    "assertion": "可测断言：规范条款落到可复算检查的最小命题。",
}


def fp(rec, key):
    return hashlib.sha256(f"{rec[key]}".encode("utf-8")).hexdigest()[:16]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    terms, related = [], {}

    n = 0
    for state in ir.STATES:
        n += 1
        terms.append({
            "term_id": f"TRM-{n:03d}", "term": state, "category": "state",
            "definition": STATE_DEF[state], "source": "uibc_core/interop_result.py",
            "related": [], "industry": ["cross-domain"],
        })
        related[state] = f"TRM-{n:03d}"

    for v, d in VERDICT_DEF.items():
        n += 1
        terms.append({
            "term_id": f"TRM-{n:03d}", "term": v, "category": "verdict",
            "definition": d, "source": "testcase-registry-offline/enums.json",
            "related": [], "industry": ["cross-domain"],
        })

    for c, d in CONCEPT_DEF.items():
        n += 1
        terms.append({
            "term_id": f"TRM-{n:03d}", "term": c, "category": "concept",
            "definition": d, "source": "testcase-registry-offline/README.md",
            "related": [], "industry": ["cross-domain"],
        })

    for r in terms:
        r["fingerprint"] = fp(r, "term_id")

    # 状态机全量转移边
    edges = []
    e = 0
    for (a, b), status in sorted(ts.RULES.items()):
        e += 1
        note = ""
        if b == "VERIFIED":
            note = "进入 VERIFIED 须新证据；REVOKED 复权还须 reinstatement；INVALID 永不可回到 VERIFIED。"
        elif status == "allowed":
            note = "坏消息（降级/横向）免许可；沉默不是升级。"
        edges.append({
            "edge_id": f"EDG-{e:03d}", "from_state": a, "to_state": b,
            "status": status, "rule_note": note,
        })
    for r in edges:
        r["fingerprint"] = fp(r, "edge_id")

    with open(OUT / "terms.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in terms:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(OUT / "state-machine.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in edges:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    from collections import Counter
    print(f"OK: 术语 {len(terms)} 条 -> ontology/terms.jsonl")
    print("类别:", dict(Counter(r["category"] for r in terms)))
    print(f"OK: 转移边 {len(edges)} 条 -> ontology/state-machine.jsonl")
    print("边状态:", dict(Counter(r["status"] for r in edges)))


if __name__ == "__main__":
    main()
