# -*- coding: utf-8 -*-
"""探针/判据库摄入：登记既有 bench 探针元数据。
元数据用途/判据族/边界取自脚本 docstring 提炼；source_path 留作回源核对。
只读梳理，不执行探针、不外联。
"""
import hashlib, json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = Path(r"D:\Workbuddy\00-总控台\bench")
OUT = ROOT / "probes" / "probes.jsonl"

# (文件名, purpose, assertion_type, lgd_t, exit_policy, expect_pattern, side_effect, boundary)
PROBES = [
    ("aps_passport.py",
     "APS 身份/委派/时效探针：只测 agent-passport-system 自测证明不了的两项——第三方能否独立验通、签名是否等于权威。子项 jcs/nan/tamper/expiry/default/authority/parity/revoke/scope。",
     "delegation", ["T1-negative-control", "T3-criterion-under-test"],
     "0=PASS，1=FAIL；每行以 APS-<项> 开头", "APS-<项>", "readonly",
     "跨实现（TS 与 Python 字节一致）需两侧产物，本机无 Node，parity 不在此列。"),
    ("channels.py",
     "通道存活自检：GitHub 三账号、126 SMTP、外部模型评审通道，只做登录/存活，不发任何东西。",
     "other", ["T2-exit-code"],
     "存活/失败按子项返回", "CHAN-<项>", "channel-alive",
     "仅验证链路可达与凭据在位，不验证内容正确性；不触发外发。"),
    ("doctrine.py",
     "试真法 T1–T5 机检：判的是机具自己守没守住五条测试，不是被检对象（元判据）。",
     "verifiability", ["T1-negative-control", "T2-exit-code", "T3-criterion-under-test",
                        "T4-description-claim", "T5-proxy-not-identity"],
     "按 rows 汇总 ok/失败", "DOC-<项>", "readonly",
     "只复核机具自检流程与记录完整性，不代被检对象下业务结论。"),
    ("env_inventory.py",
     "环境清单探针：把本机可用解释器、工具链、工作线目录、虚拟环境、共享技能落成机器可读清单；只报路径与版本，不读凭据、不联网。",
     "other", ["T2-exit-code"],
     "清单落盘，状态按可用/缺失", "ENV-<项>", "readonly",
     "只记录环境事实，不评价充分性；依赖缺失标 gap。"),
    ("send_audit.py",
     "外发审计：核对三件是否真在外部可见、回执是否在案；只读。",
     "evidence-preservation", ["T4-description-claim"],
     "可见/在案与不符项", "AUDIT-<项>", "outbound-audit",
     "只读核对快照与回执，不重新发布；快照过期如实标 stale。"),
    ("w3c_aiam_consistency.py",
     "w3c-aiam 线一致性探针：把文档之间互相矛盾变成可执行判定，只做机械对账，不做质量评价。",
     "transparency", ["T4-description-claim"],
     "打印 CONSISTENCY: PASS，否则列全部不符项", "CONSISTENCY:", "readonly",
     "只查机械一致性，不评价内容优劣或先进性。"),
    ("w3c_s6_receipts.py",
     "S6 回执门：每条外审回执是否匹配它自己当前指向的文档；旧稿回执不覆盖将实际发出的纯文本邮件。",
     "record-binding", ["T3-criterion-under-test", "T4-description-claim"],
     "Exit 0=PASS，1=FAIL；每行 S6:", "S6:", "readonly",
     "比对 target 字段指向的当前文件；捆绑包内从干净克隆可跑，不写绝对路径。"),
    ("w3c_s9_visibility.py",
     "S9 门：读带日期的可见性快照，不直连 GitHub 实时探测；因实时连接会受网络波动误红。",
     "verifiability", ["T4-description-claim"],
     "Exit 0=PASS，1=FAIL；每行 S9:", "S9:", "readonly",
     "仅在无快照/快照过期/快照判词与主张不符三种情形判红；不做实时外联。"),
]


def fp(rec):
    return hashlib.sha256(f"{rec['probe_id']}|{rec['source_path']}".encode("utf-8")).hexdigest()[:16]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows, missing = [], []
    for i, (fn, purpose, at, lgd, policy, pat, se, boundary) in enumerate(PROBES, 1):
        src = BENCH / "probes" / fn
        if not src.exists():
            missing.append(str(src))
        rows.append({
            "probe_id": f"PRB-{i:03d}",
            "name": fn[:-3],
            "source_path": str(src),
            "purpose": purpose,
            "assertion_type": at,
            "lgd_t": lgd,
            "exit_code_policy": policy,
            "expect_pattern": pat,
            "side_effect": se,
            "boundary": boundary,
            "evidence": {"class": "unspecified", "note": "探针元数据登记，未在本轮复跑"},
            "status": "draft",
            "case_link": [],
        })
    for r in rows:
        r["fingerprint"] = fp(r)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"OK: {len(rows)} 条探针 -> {OUT}")
    if missing:
        print("WARN 源文件缺失:", *missing, sep="\n  ")


if __name__ == "__main__":
    main()
