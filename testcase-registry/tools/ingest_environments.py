# -*- coding: utf-8 -*-
"""环境与依赖矩阵库摄入：登记实测环境分层、现读 bench venv、扫描依赖锁。
只读；版本/路径以实测清单为准，缺件记 missing，不凭记忆补版本。
"""
import hashlib, json, glob
from pathlib import Path
try:
    import tomllib
except ImportError:
    tomllib = None

ROOT = Path(__file__).resolve().parent.parent
BENCH = Path(r"D:\Workbuddy\00-总控台\bench")
SRC = Path(r"D:\Workbuddy\uibc-core-clean")
OUT = ROOT / "environments" / "environments.jsonl"

SRC_NOTE = "bench/环境清单.md（2026-11-23 实探）"

# 静态分层事实（版本/路径取自实测清单，非本轮新测）
STATIC = [
    ("host-os", "本机操作系统", "Windows 10 19045 / DESKTOP-IGJBTUB / pwsh 7.6.4", "ok",
     "物理机；服务与凭据随本机，交回前须迁出。", []),
    ("interpreter", "Python 并存双运行时", "py -3.12（系统 Python312）；python=沙箱运行时 3.13.18", "partial",
     "裸 python 会落沙箱运行时；跑哪批用例须显式记录解释器。", []),
    ("runtime-toolchain", "版本控制/网络/shell", "git 2.47.1 / curl 8.13.0(Schannel) / pwsh 7.6.4", "ok",
     "docker/java/dotnet/make/7z 不在 PATH；容器化部署本机无法起。", []),
    ("node", "Node 运行时", "node v22.23.2 / npm 10.9.8", "ok",
     "跨实现 TS↔Python 字节一致需两侧产物，本机侧仅 Node 在位。", []),
    ("disk", "可用磁盘", "C: 30.2 GB / D: 578.8 GB / F: 不存在", "partial",
     "引用 F 盘家底 SSOT 的门禁项在本机一律记未过；缺盘不补假路径。", []),
    ("cloud-host", "云主机", "vm（Linux，Python 3.12.11，Bash 可用）", "partial",
     "尚未纳入台子复跑矩阵；多环境任务按目标机绑定，不在他机代跑。", []),
]

LOCK_GLOBS = ["requirements*.txt", "pyproject.toml", "Pipfile", "poetry.lock", "package.json", "package-lock.json"]


def fp(rec):
    return hashlib.sha256(f"{rec['env_id']}|{rec['layer']}|{rec['name']}".encode("utf-8")).hexdigest()[:16]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows, i = [], 0

    for layer, name, version, status, note, deps in STATIC:
        i += 1
        rows.append({
            "env_id": f"ENV-{i:03d}", "layer": layer, "name": name, "version": version,
            "location": "本机 / vm", "status": status, "locked_deps": deps,
            "note": note, "boundary": f"来源：{SRC_NOTE}；本轮未重新实测版本。",
            "repro": {"machine": None, "at": None, "by": None},
        })

    # 现读 bench 虚拟环境
    for v in sorted(BENCH.glob(".venv*")):
        i += 1
        py = v / "Scripts" / "python.exe"
        rows.append({
            "env_id": f"ENV-{i:03d}", "layer": "virtualenv", "name": v.name,
            "version": "未实测", "location": str(v),
            "status": "partial", "locked_deps": [],
            "note": "venv 归属与已装依赖待登记；当前无归属台账。",
            "boundary": "版本未在本轮实测，不填默认解释器版本。",
            "repro": {"machine": None, "at": None, "by": None},
        })

    # 依赖锁扫描：解析 pyproject optional-dependencies 分组
    pyproject = SRC / "pyproject.toml"
    extras = {}
    pyver = None
    if tomllib and pyproject.exists():
        meta = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        pyver = meta.get("project", {}).get("requires-python")
        extras = meta.get("project", {}).get("optional-dependencies", {})
    dep_groups = {k: list(v) for k, v in extras.items()}
    lock_files = sorted({Path(p).name for g in LOCK_GLOBS
                         for p in glob.glob(str(SRC / "**" / g), recursive=True)})
    i += 1
    rows.append({
        "env_id": f"ENV-{i:03d}", "layer": "dependency-lock",
        "name": "仓内依赖矩阵", "version": pyver, "location": "uibc-core-clean/pyproject.toml",
        "status": "partial" if dep_groups else "gap",
        "locked_deps": dep_groups,
        "note": "核心为标准库；第三方依赖按 extras 分组：verify/smt/conformance/test/interop。钉版项（z3、向量语料、capsule）版本随回执摘要固化。",
        "boundary": "无顶层 lock 文件；跨版本复算前须用锁文件固化各组解析版本，避免不同 solver/runner 打出不同结果。",
        "repro": {"machine": None, "at": None, "by": None},
    })

    for r in rows:
        r["fingerprint"] = fp(r)

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    from collections import Counter
    print(f"OK: {len(rows)} 条环境 -> {OUT}")
    print("分层分布:", dict(Counter(r["layer"] for r in rows)))
    print("依赖分组:", {k: len(v) for k, v in dep_groups.items()})


if __name__ == "__main__":
    main()
