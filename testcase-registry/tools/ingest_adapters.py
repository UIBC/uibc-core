# -*- coding: utf-8 -*-
"""适配器/互操作注册表摄入：扫描 adapters 协议族，登记 registry 三表骨架。
只读；跨实现 parity 两侧产物不齐时记 none/gap，不宣称一致。
"""
import hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(r"D:\Workbuddy\uibc-core-clean")
OUT = ROOT / "adapters" / "adapters.jsonl"

PROTO = {
    "a2a": ("protocol", "A2A↔UIBC 概念映射与消息/工件/技能适配；推送通知与长任务不在范围。"),
    "frameworks": ("framework", "框架钩子（零依赖、不 import 框架）：把工具调用记录为可验证证据并封存 Evidence Root。"),
    "tencentdb-agent-memory": ("memory", "Agent 记忆协议适配：SPEC 与记忆校验脚本。"),
}

REGISTRIES = [
    ("certificate-registry", "certificates.jsonl", "registry", "签发证书登记（镜像 cert-issue 产物）；空骨架，路径稳定。"),
    ("revocation-registry", "revocations.jsonl", "registry", "签名吊销登记；采信前必须验签。"),
    ("dispute-registry", "disputes.jsonl", "registry", "争议标记；只标注不静默阻断，争议 ≠ 吊销。"),
]


def fp(rec):
    return hashlib.sha256(f"{rec['adapter_id']}|{rec['location']}".encode("utf-8")).hexdigest()[:16]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    i = 0

    adp_root = SRC / "adapters"
    for dirname, (kind, role) in PROTO.items():
        d = adp_root / dirname
        files = sorted(x.name for x in d.rglob("*") if x.is_file()) if d.exists() else []
        i += 1
        rows.append({
            "adapter_id": f"ADP-{i:03d}",
            "kind": kind,
            "name": dirname,
            "location": f"uibc-core-clean/adapters/{dirname}",
            "role": role,
            "file_count": len(files),
            "parity_mode": "none",
            "parity_status": "gap",
            "boundary": "跨实现一致性需两侧产物齐备；当前本仓单侧，未记 parity 一致。",
            "status": "draft",
        })

    for name, fname, kind, role in REGISTRIES:
        d = SRC / "registry"
        p = d / fname
        count = sum(1 for _ in p.read_text(encoding="utf-8").splitlines() if _.strip()) if p.exists() else 0
        i += 1
        rows.append({
            "adapter_id": f"ADP-{i:03d}",
            "kind": kind,
            "name": name,
            "location": f"uibc-core-clean/registry/{fname}",
            "role": role,
            "file_count": count,
            "parity_mode": "none",
            "parity_status": "gap",
            "boundary": "append-only；更正引用旧条目；吊销/争议采信前验签。",
            "status": "draft",
        })

    for r in rows:
        r["fingerprint"] = fp(r)

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    from collections import Counter
    print(f"OK: {len(rows)} 条适配器/注册表 -> {OUT}")
    print("类别分布:", dict(Counter(r["kind"] for r in rows)))


if __name__ == "__main__":
    main()
