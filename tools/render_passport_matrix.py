#!/usr/bin/env python3
"""render_passport_matrix.py — 由 docs/PASSPORT-MATRIX.json 生成证据可用性观察页

单一真源是 curated JSON；`--run` 现在只写 sidecar probe，不覆盖它。
`--write` 重渲 MD/BOARD，`--check` 校验三者一致。
  python tools/render_passport_matrix.py --write
  python tools/render_passport_matrix.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
J_PATH = DOCS / "PASSPORT-MATRIX.json"
MD_PATH = DOCS / "PASSPORT-MATRIX.md"
HTML_PATH = DOCS / "PASSPORT-MATRIX-BOARD.html"

SHORT = {
    "APS (IETF draft-pidlisnyi-aps)": "APS（IETF）",
    "APIS v2.1 (Passport Alliance)": "APIS v2.1",
    "AIP (IETF draft-singla) did:aip": "AIP·singla",
    "AIP (IETF draft-prakash) aip:web": "AIP·prakash",
    "AIAgentMark v1.0 (个人自持)": "AIAgentMark",
}
MARK = {"PASS": "●", "JUDGE": "◐", "UNKNOWN": "○", "FAIL": "✕"}
KIND_SHORT = {
    "executed_vendor_sdk": "作者跑厂商 SDK",
    "executed_self_reproduction": "作者自建复现",
    "spec_text_only": "仅规范文本",
    "author_claim_unreproduced": "作者声明·无可重放工件",
    "not_run_no_sample": "未跑·无样例",
    "not_found_no_implementation": "未发现公开实现",
}
COLOR = {"PASS": "#3fb950", "JUDGE": "#d29922", "UNKNOWN": "#98a4b3", "FAIL": "#f85149"}
BG = {"PASS": "background:#122117;color:#3fb950;border:1px solid #2a4a2f",
      "JUDGE": "background:#1f1a10;color:#d29922;border:1px solid #4a3a1a",
      "UNKNOWN": "background:#171d25;color:#98a4b3;border:1px solid #2a323d",
      "FAIL": "background:#1f1315;color:#f85149;border:1px solid #4a2a2a"}


def load():
    j = json.loads(J_PATH.read_text(encoding="utf-8"))
    j["json_sha256_16"] = hashlib.sha256(
        json.dumps({k: v for k, v in j.items() if k != "json_sha256_16"},
                   ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    return j


def render_md(j) -> str:
    t = j["totals"]
    hdr = "| 体系 | " + " | ".join(f"C{i+1}" for i in range(len(j["checks"]))) + " |"
    sep = "|---|" + "---|" * len(j["checks"])
    rows = []
    for s in j["systems"]:
        cells = []
        for c in j["checks"]:
            r = next((x for x in j["results"] if x["system"] == s and x["check"] == c), None)
            cells.append(MARK[r["verdict"]] if r else "—")
        rows.append(f"| {SHORT[s]} | " + " | ".join(cells) + " |")
    env = j.get("env", {})
    lines = [
        "# 五方 AI 护照规范：证据可用性观察（非排名）", "",
        f"生成时间：{j['generated_at']}　·　JSON sha256[:16] `{j['json_sha256_16']}`", "",
        f"观测日期：{j.get('as_of', j['generated_at'][:10])}。**这是描述性快照，不是实测排名、认证或独立第三方评测。**", "",
        "## 一、总表", "", hdr, sep, *rows, "",
        f"合计 **{t['PASS']} ● / {t['JUDGE']} ◐ / {t['UNKNOWN']} ○ / {t['FAIL']} ✕**，"
        f"共 {len(j['results'])} 项判读。", "",
        "**图例**：● 有执行证据（厂商 SDK 自跑或自建复现，**非独立第三方实测**）　◐ 依规范/作者声明可判、本次无可重放工件　○ 本次未跑 / 未获样例 / 不可判定　✕ 缺该功能或本次未发现公开实现", "",
        "> **读法**：独立第三方实测 **0 格**。`●` 不等于厂商实现通过，`✕` 不等于规范否定该能力。", "",
        "## 二、六项检查是什么意思", "",
        "- **C1 签名可离线验**：拿凭证 + 签发公钥，不联网能否验通。",
        "- **C2 内容绑定**：改一个字段，验签是否必然失败。",
        "- **C3 规范化确定**：键序打乱后规范串是否一致（JCS 是否写死）。",
        "- **C4 标识可解析**：只给标识串，无上下文能否解析出文档。",
        "- **C5 吊销可追**：吊销是否是一条第三方可验的证据，而非后台数据库里的记录。",
        "- **C6 第三方可跑**：有没有别人能装、能跑的东西（有实现≠有测试，但没实现一定没第三方测试）。", "",
        "## 三、逐条判读", "",
        "| 体系 | 检查 | 判读 | 证据类型 | 依据 |", "|---|---|---|---|---|",
    ]
    for r in j["results"]:
        lines.append(f"| {SHORT[r['system']]} | {r['check']} | {MARK[r['verdict']]} | "
                     f"{KIND_SHORT.get(r.get('evidence_kind'), r.get('evidence_kind','UNCLASSIFIED'))} | "
                     f"{r['detail'].replace('|', '/')} |")
    lines += ["", "## 四、自限（不藏）", "",
              f"1. {len(j['results'])} 项里 `●` 有 {t['PASS']} 项，其中 0 项是独立第三方实测；`●` 只表示有作者侧执行证据；",
              "2. APS C5（撤销记录实测）与 C6（npm/跨实现 8/8）当前**无可重放脚本/锁文件/原始输出**，已降为 ◐ 并标 `author_claim_unreproduced`；",
              "3. AIAgentMark 的 `●` 为本仓库自建签验复现，不是厂商实现；其官方 SPEC 为 0.1 draft/pre-release，产品口径 v1.0，不能写成正式标准；",
              "4. 否定性“未发现实现/无 SDK”是带时效的检索结论，未复核厂商自述测试数字；",
              "5. 网络探针不把 `example.com` 的 404 当作规范解析入口不存在的证据；",
              "复跑（离线，缺 APS SDK 时明确 PARTIAL/exit 3）：`python tools/passport_matrix.py --check`；"
              "允许部分：`--check --allow-partial`；`--run` 只写 sidecar，不覆盖 curated JSON。", "",
              "环境：" + f"Python {env.get('python','?')} / agent-passport-system "
              f"{env.get('agent_passport_system','?')} / cryptography {env.get('cryptography','?')}", ""]
    return "\n".join(lines)


def render_html(j) -> str:
    t = j["totals"]
    head = "".join(f'<th style="text-align:center">C{i+1}</th>' for i in range(len(j["checks"])))
    body = ""
    for s in j["systems"]:
        tds = ""
        for c in j["checks"]:
            r = next((x for x in j["results"] if x["system"] == s and x["check"] == c), None)
            tds += (f'<td style="text-align:center;{BG[r["verdict"]]}">'
                    f'<span style="font-size:16px">{MARK[r["verdict"]]}</span></td>') if r else "<td>—</td>"
        body += f"<tr><td><b>{SHORT[s]}</b></td>{tds}</tr>\n"
    det = ""
    esc = html.escape
    for r in j["results"]:
        det += (f'<tr><td>{esc(SHORT[r["system"]])}</td>'
                f'<td style="color:{COLOR[r["verdict"]]}">{MARK[r["verdict"]]} '
                f'{esc(r["check"].split("（")[0])}</td>'
                f'<td>{esc(KIND_SHORT.get(r.get("evidence_kind"), r.get("evidence_kind","UNCLASSIFIED")))}</td>'
                f'<td style="color:#98a4b3;font-size:12.5px">{esc(r["detail"])}</td></tr>\n')
    legend = "".join(f'<span style="color:{COLOR[v]}">{MARK[v]} {n} {esc(KIND_SHORT.get(v, "（有执行证据）" if v == "PASS" else ""))}</span>' for v, n in t.items())
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>五方 AI 护照规范 · 证据可用性观察（非排名）</title><style>
body{{margin:0;background:#0e1116;color:#e6edf3;font:15px/1.6 -apple-system,"Segoe UI","PingFang SC",sans-serif}}
.wrap{{max-width:1040px;margin:0 auto;padding:32px 24px 60px}}
h1{{font-size:24px;margin:0 0 6px}} .sub{{color:#98a4b3;font-size:13px;margin-bottom:24px}}
h2{{font-size:17px;margin:32px 0 12px;padding-left:11px;border-left:3px solid #58a6ff}}
table{{width:100%;border-collapse:collapse;font-size:13.5px;background:#151a22;border:1px solid #232b36;margin:8px 0}}
th,td{{padding:8px 10px;border:1px solid #232b36;vertical-align:top}}
th{{background:#1b222c;font-size:12.5px;color:#c9d4e0}}
.legend{{display:flex;gap:18px;font-size:13px;margin:10px 0 0;flex-wrap:wrap}}
.note{{color:#98a4b3;font-size:13px;margin:10px 0}}
.hl{{background:#141d16;border:1px solid #2a4a2f;border-radius:10px;padding:16px 18px;margin:14px 0}}
code{{background:#1b222c;padding:1px 5px;border-radius:4px;font-size:12.5px}}
</style></head><body><div class="wrap">
<h1>五方 AI 护照规范 · 证据可用性观察（非排名）</h1>
<div class="sub">{j['generated_at']} · {len(j['results'])} 条判读 · JSON sha256[:16] <code>{j['json_sha256_16']}</code></div>
<div class="hl"><b>描述性证据可用性快照（as of {esc(str(j.get('as_of', j['generated_at'][:10])))}），不是实测排名、认证或独立第三方评测。</b>
<br><b>{t['PASS']} 个 ● 里独立第三方实测为 0 格</b>：它们只表示作者侧厂商 SDK 自跑或本仓库自建复现；不能外推成"这家整体合格"。</div>
<h2>一、矩阵</h2>
<table><tr><th style="width:22%">体系</th>{head}</tr>
{body}</table>
<div class="legend">{legend}</div>
<h2>二、逐条判读（含证据类型与依据）</h2>
<table><tr><th style="width:13%">体系</th><th style="width:12%">检查</th><th style="width:20%">证据类型</th><th>判读依据</th></tr>
{det}</table>
<h2>三、自限</h2>
<div class="note">
1. {t['PASS']} 个 ● 里有 0 个独立第三方实测；只表示作者侧执行证据；<br>
2. APS C5/C6 目前无可重放脚本、锁文件或原始输出，已降为 ◐（author_claim_unreproduced）；<br>
3. AIAgentMark ● 为本仓库自建签验复现，非厂商实现；官方 SPEC 是 0.1 draft/pre-release，产品口径 v1.0；<br>
4. 否定性“未发现实现/无 SDK”是带时效检索结论，未复核厂商自述测试数字；<br>
5. 不把 <code>example.com</code> 的 404 当作规范无解析入口的证据；<br>
复跑：<code>python tools/passport_matrix.py --check</code>（缺 APS SDK 为 PARTIAL/exit 3；可用 <code>--allow-partial</code> / <code>--run</code> 只写 sidecar）。
</div>
</div></body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args()

    if not J_PATH.exists():
        print("MISSING docs/PASSPORT-MATRIX.json")
        return 2
    j = load()
    md, html = render_md(j), render_html(j)

    if a.write:
        MD_PATH.write_text(md, encoding="utf-8", newline="\n")
        HTML_PATH.write_text(html, encoding="utf-8", newline="\n")
        print(f"WROTE {MD_PATH.name} ({len(md.encode())} B), {HTML_PATH.name} ({len(html.encode())} B), "
              f"json sha {j['json_sha256_16']}")
        return 0

    fails = []
    if not MD_PATH.exists() or MD_PATH.read_text(encoding="utf-8") != md:
        fails.append("PASSPORT-MATRIX.md 与 JSON 生成的版本不一致")
    if not HTML_PATH.exists() or HTML_PATH.read_text(encoding="utf-8") != html:
        fails.append("PASSPORT-MATRIX-BOARD.html 与 JSON 生成的版本不一致")
    if fails:
        print("FAIL")
        for f in fails:
            print(" -", f)
        return 1
    print("OK passport matrix docs match the JSON")
    return 0


if __name__ == "__main__":
    sys.exit(main())
