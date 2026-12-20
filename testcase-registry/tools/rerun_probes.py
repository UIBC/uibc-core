# -*- coding: utf-8 -*-
"""闸内离线复跑 21 条待复核探针。

纪律：
- 仅在本地 uibc-core-clean 工作目录复跑；结论记 self-run / internal，不得记为外人实测。
- 不凑判词：探针行为与 expect 不符时记 INCONCLUSIVE 并保留实际退出码与输出尾部。
- 正向 expect.exit=0 -> 被测件 PASS；负向 expect.exit=1（探针按设计拒绝篡改包）-> 被测件 FAIL。
"""
import json
import os
import shlex
import subprocess
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "exports", "pending-probes.json")
OUT = os.path.join(BASE, "exports", "rerun-results.json")
WORKDIR = r"D:\Workbuddy\uibc-core-clean"
TIMEOUT = 180


def tail(text, n=600):
    if not text:
        return ""
    return text[-n:]


def main():
    data = json.load(open(SRC, encoding="utf-8"))
    probes = data["probes"]
    results = []
    counts = {"PASS": 0, "FAIL": 0, "INCONCLUSIVE": 0}

    for p in probes:
        expect = p["probe"].get("expect", {})
        expect_exit = expect.get("exit")
        expect_contains = expect.get("stdout_contains")
        cmd = p["probe"]["cmd"]
        args = shlex.split(cmd)
        entry = {
            "case_id": p["case_id"],
            "title": p.get("title"),
            "cmd": cmd,
            "expect": expect,
            "actual_exit": None,
            "stdout_tail": "",
            "stderr_tail": "",
            "probe_consistent": None,
            "verdict": None,
            "evidence_class": "self-run",
            "relationship": "internal",
            "run_by": "internal-self",
            "run_at_utc": None,
            "note": "",
        }
        try:
            proc = subprocess.run(
                args,
                cwd=WORKDIR,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT,
            )
            rc = proc.returncode
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
            entry["actual_exit"] = rc
            entry["stdout_tail"] = tail(stdout)
            entry["stderr_tail"] = tail(stderr)

            exit_match = (expect_exit is None) or (rc == expect_exit)
            contain_match = (not expect_contains) or (expect_contains in stdout)
            consistent = exit_match and contain_match
            entry["probe_consistent"] = consistent

            if consistent:
                # 负向夹具：探针按设计拒绝（exit 1），被测件判 FAIL；正向通过判 PASS。
                entry["verdict"] = "FAIL" if expect_exit == 1 else "PASS"
            else:
                entry["verdict"] = "INCONCLUSIVE"
                entry["note"] = (
                    f"探针行为与预期不符: expect_exit={expect_exit} actual_exit={rc} "
                    f"expect_contains={expect_contains!r}"
                )
        except FileNotFoundError as e:
            entry["verdict"] = "INCONCLUSIVE"
            entry["probe_consistent"] = False
            entry["note"] = f"命令或依赖缺失: {e}"
        except subprocess.TimeoutExpired:
            entry["verdict"] = "INCONCLUSIVE"
            entry["probe_consistent"] = False
            entry["note"] = f"超时 {TIMEOUT}s"
        except Exception as e:  # noqa: BLE001
            entry["verdict"] = "INCONCLUSIVE"
            entry["probe_consistent"] = False
            entry["note"] = f"复跑异常: {type(e).__name__}: {e}"

        entry["run_at_utc"] = datetime.now(timezone.utc).isoformat()
        counts[entry["verdict"]] = counts.get(entry["verdict"], 0) + 1
        results.append(entry)
        print(
            f"{p['case_id']}  exit={entry['actual_exit']}  "
            f"consistent={entry['probe_consistent']}  verdict={entry['verdict']}"
        )

    out = {
        "meta": {
            "rerun_total": len(results),
            "counts": counts,
            "workdir": WORKDIR,
            "evidence_class": "self-run",
            "relationship": "internal",
            "note": "本地自跑复核；非第三方/外人实测。探针命令与预期来自 pending-probes.json。",
            "run_at_utc": datetime.now(timezone.utc).isoformat(),
        },
        "results": results,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("\n=== 汇总 ===")
    print(json.dumps(counts, ensure_ascii=False))
    print(f"回执: {OUT}")


if __name__ == "__main__":
    main()
