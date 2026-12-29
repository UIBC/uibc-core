# -*- coding: utf-8 -*-
"""lgd_six.py —— 用 PASSPORT-MATRIX 的同一套六项（C1..C6），对 LGD Passport 自己跑一遍。

为什么单独一个脚本：`tools/passport_matrix.py` 的六项是拿来判**别人**的（APS / AIAgentMark /
APIS / AIP ×2），方法是"装他们的实现、按他们的规范复现"。拿同一张表判自己，很容易把
"我自测通过"写成"第三方可跑"，那是两种证据。所以这里把"自家六项"单列，逐项写清预期、
实跑、依据，并把 C6 这类只能由外人给出结论的项**明写为未测**。

用法：
    set PYTHONPATH=<lgd-passport 源码 src>
    python -X utf8 tools/lgd_six.py
退出码：0 = 每一项都落在事先声明的预期上；1 = 有偏离（偏离比失败更重要，说明预期写错了）。
"""
import json
import os
import sys
import time

SRC = os.environ.get("LGD_PASSPORT_SRC")
if SRC:
    sys.path.insert(0, SRC)

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    import lgd_passport as lp
except Exception as e:  # 环境问题与判据问题要分开，别混成一个红
    print("ENV: 无法导入 lgd_passport / cryptography -> %s" % e)
    sys.exit(2)

NOW = 1770000000  # 固定钟点：向量必须可复现
FINDINGS = []


def note(check, expect, got, evidence):
    FINDINGS.append({"check": check, "expect": expect, "got": got, "evidence": evidence})
    flag = "OK " if expect == got else "DEV"
    print("%s %-3s 预期 %-22s 实测 %-22s %s" % (flag, check, expect, got, evidence))


def _keys():
    iss = Ed25519PrivateKey.generate()
    agent = Ed25519PrivateKey.generate()
    return iss, agent


def _passport(scopes=("tool:read_text",)):
    iss, agent = _keys()
    tok = lp.issue_passport(
        iss, "issuer-kid-1", "agent:demo", agent.public_key(), "org:demo",
        list(scopes), "sha256:00", issuer="https://issuer.example",
        ttl=3600, now=NOW, jti="jti-demo-1",
    )
    return tok, {"issuer-kid-1": iss.public_key()}, iss, agent


def c1():
    """签名可离线验：只给护照 + 钉住的签发方公钥，不回连任何人。"""
    tok, trust, _, _ = _passport()
    try:
        p = lp.verify_passport(tok, trust, now=NOW)
        note("C1", "PASS", "PASS", "verify_passport 离线通过，sub=%s" % p.get("sub"))
    except lp.Reject as e:
        note("C1", "PASS", "REJECT", "%s (%s)" % (e, e.code))


def c2():
    """内容绑定：改一个字段，验签必须失败。"""
    tok, trust, _, _ = _passport()
    h, p, s = tok.split(".")
    body = json.loads(lp.unb64u(p))
    body["sub"] = "agent:attacker"
    tampered = "%s.%s.%s" % (h, lp.b64u(lp.jcs(body)), s)
    try:
        lp.verify_passport(tampered, trust, now=NOW)
        note("C2", "REJECT", "PASS", "改了 sub 还能验通 —— 内容没绑定")
    except lp.Reject as e:
        note("C2", "REJECT", "REJECT", "改 sub 后拒因 %s" % (e.code,))


def c3():
    """规范化确定：键序打乱后规范串必须一致（含刁钻数字）。"""
    a = lp.jcs({"b": 1, "a": {"y": [3, 2, 1], "x": True}})
    b = lp.jcs({"a": {"x": True, "y": [3, 2, 1]}, "b": 1})
    n1 = lp.jcs([1e30, -0.0, 333333333.33333329])
    n2 = lp.jcs([1e30, -0.0, 333333333.33333329])
    got = "SAME_BYTES" if (a == b and n1 == n2) else "DIFFERS"
    note("C3", "SAME_BYTES", got, "换键序同串；数字串重算同串")


def c4():
    """标识可解析：两种失败必须分开报（语法不成立 / 语法成立但无人认领）。"""
    reg = {"agent:known": {"subject_type": "agent", "controller": "org:demo"}}
    codes = []
    for ident in ("AGENT:BAD", "agent:nobody", "agent:known"):
        try:
            r = lp.resolve_identifier(ident, reg)
            codes.append("RESOLVED:" + r["controller"])
        except lp.Reject as e:
            codes.append(e.code)
    want = ["IDENTIFIER_MALFORMED", "IDENTIFIER_UNRESOLVABLE", "RESOLVED:org:demo"]
    note("C4", "SPLIT", "SPLIT" if codes == want else "COLLAPSED", " -> ".join(codes))


def c5():
    """吊销可追：吊销是一条离线可验的证据，而不是后台库里的一个字段。"""
    iss, _ = _keys()
    trust = {"issuer-kid-1": iss.public_key()}
    tok = lp.issue_revocation_list(iss, "issuer-kid-1", ["jti-demo-1"], NOW, 600, jti="rl-1")
    try:
        body = lp.verify_revocation_list(tok, trust, now=NOW)
        listed = "jti-demo-1" in json.dumps(body)
        # 陈旧：同一张清单，问一个更晚的钟点，必须因为该重取而拒
        stale = "FRESH"
        try:
            lp.verify_revocation_list(tok, trust, now=NOW + 4000)
        except lp.Reject as e:
            stale = e.code
        got = "VERIFIABLE" if (listed and stale != "FRESH") else "WEAK"
        note("C5", "VERIFIABLE", got, "清单离线验签通过且含该 jti；超龄问询拒因 %s" % stale)
    except lp.Reject as e:
        note("C5", "VERIFIABLE", "REJECT", "%s (%s)" % (e, e.code))


def c6():
    """第三方可跑：这一项脚本不能自己给自己发结论。"""
    wheels = []
    for root in (r"D:\Workbuddy\00-总控台\发布前审查\out\AITB_release_203_20261129",):
        if os.path.isdir(root):
            wheels += [f for f in os.listdir(root) if f.startswith("lgd_passport") or f.startswith("lgd-passport")]
    ev = "本机有构建物 %s；无数第三方跑过的记录 -> 只能记 ◐（可装、无外人实测）" % (wheels or "（未找到）")
    note("C6", "UNMEASURED", "UNMEASURED", ev)


def main():
    print("LGD Passport 六项自审 · 六项定义与 PASSPORT-MATRIX 一致 · 钟点固定 %d" % NOW)
    for f in (c1, c2, c3, c4, c5, c6):
        f()
    dev = [x for x in FINDINGS if x["expect"] != x["got"]]
    print("\n合计 %d 项，落在预期上 %d 项，偏离 %d 项。" % (len(FINDINGS), len(FINDINGS) - len(dev), len(dev)))
    if dev:
        for x in dev:
            print("  偏离 %s：预期 %s 实际 %s" % (x["check"], x["expect"], x["got"]))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
