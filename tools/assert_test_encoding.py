#!/usr/bin/env python3
"""AST ratchet for unencoded text-mode subprocess calls (#958).

Counts subprocess.run/call/check_call/check_output/Popen calls that pass
text=True (or universal_newlines=True) but no encoding= (or encoding=None).
The default scan is tests/. A budget lets the existing debt land without
pretending it is zero; new unencoded calls above the budget fail.

    python tools/assert_test_encoding.py --max 196
    python tools/assert_test_encoding.py tests --json
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

FUNCS = {"run", "call", "check_call", "check_output", "Popen"}


def _source_findings(source, path):
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [{"path": str(path), "line": exc.lineno or 0, "call": "SyntaxError",
                 "message": str(exc)}]
    aliases = {"subprocess"}
    func_aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "subprocess":
                    aliases.add(a.asname or "subprocess")
        elif isinstance(node, ast.ImportFrom) and node.module == "subprocess":
            for a in node.names:
                if a.name in FUNCS:
                    func_aliases.add(a.asname or a.name)
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = None
        if isinstance(func, ast.Attribute) and func.attr in FUNCS:
            if isinstance(func.value, ast.Name) and func.value.id in aliases:
                name = func.attr
        elif isinstance(func, ast.Name) and func.id in func_aliases:
            name = func.id
        if name is None:
            continue
        kws = {k.arg: k.value for k in node.keywords if k.arg}
        literal_true = lambda v: isinstance(v, ast.Constant) and v.value is True  # noqa: E731
        if not (literal_true(kws.get("text")) or literal_true(kws.get("universal_newlines"))):
            continue
        enc = kws.get("encoding", "missing")
        if "encoding" in kws and not (isinstance(enc, ast.Constant) and enc.value is None):
            continue
        out.append({"path": str(path).replace("\\", "/"), "line": node.lineno,
                    "call": name, "message": "text-mode subprocess call has no encoding="})
    return out


def scan_paths(paths):
    findings = []
    for raw in paths:
        p = Path(raw)
        files = [p] if p.is_file() else sorted(p.rglob("*.py"))
        for f in files:
            if any(part in {".git", ".venv", "venv", "__pycache__", ".pytest_cache"} for part in f.parts):
                continue
            try:
                source = f.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                findings.append({"path": str(f), "line": 0, "call": "UNREADABLE", "message": str(exc)})
                continue
            findings.extend(_source_findings(source, f))
    return findings


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("paths", nargs="*", default=["tests"], help="files or directories (default: tests)")
    ap.add_argument("--max", type=int, default=None, help="allowed number of findings; more fails")
    ap.add_argument("--fail-on-findings", action="store_true", help="fail on any finding without a budget")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    findings = scan_paths(args.paths or ["tests"])
    files = sorted({f["path"] for f in findings})
    if args.json:
        print(json.dumps({"findings": findings, "count": len(findings), "files": len(files),
                          "budget": args.max}, ensure_ascii=False, indent=2))
    else:
        for f in sorted(findings, key=lambda x: (x["path"], x["line"])):
            print(f"{f['path']}:{f['line']}: {f['message']} ({f['call']})")
        print(f"unencoded text-mode subprocess calls: {len(findings)} in {len(files)} files"
              + (f" (budget {args.max})" if args.max is not None else ""))
    over = args.max is not None and len(findings) > args.max
    if over:
        print(f"FAIL encoding ratchet: {len(findings)} > {args.max}; add encoding='utf-8' "
              "to new text-mode subprocess calls", file=sys.stderr)
    if args.fail_on_findings and len(findings):
        return 1
    return 1 if over else 0


if __name__ == "__main__":
    raise SystemExit(main())
