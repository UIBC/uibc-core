#!/usr/bin/env python3
"""Assert that every command we hand an outsider resolves inside the artifact.

Why this exists
---------------
On 2026-12-24 Chris Hopley and Konrad Gruszka each did the obvious thing: they
downloaded uibc_core-0.5.10.tar.gz from PyPI and ran the command we had given
them. Two files were missing from the archive -- tools/anchor_fold_domain_check.py
and the tests that carry ABSENT / NOT_RUN -- because the tooling had been written
after the 0.5.10 build and nobody re-read the archive. Chris reported:

    python: can't open file '.../tools/anchor_fold_domain_check.py':
    [Errno 2] No such file or directory

This is the fourth instance of one failure shape: we measured the tree we had,
not the artifact we handed over. (The receipt bytes were measured against the
working copy, the mail gate emitted text/plain, the lab bundle printed ACCEPTABLE
against a directory.) The fix for a shape that keeps recurring is a gate, not a
resolution to be more careful.

What it checks
--------------
docs/shipped-commands.json lists each outward-facing command and the path it
needs. This tool resolves every path inside the given artifact -- an unpacked
directory, a .tar.gz, or a .zip -- and exits 1 naming the paths that are absent,
empty, or that do not contain the token the entry declares.

It does not run the commands. It answers one question: could the reader have run
it at all.
"""
from __future__ import annotations

import argparse
import io
import json
import pathlib
import sys
import tarfile
import zipfile

__version__ = "uibc-shipped-commands-v0"


def load_manifest(path: pathlib.Path) -> dict:
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


class Artifact:
    """A read-only view of names inside an artifact, with two backends."""

    def __init__(self, root: pathlib.Path):
        self.root = root
        self._tar = None
        self._zip = None
        self._prefix = ""
        if root.is_dir():
            self.kind = "dir"
            self._names = None
        elif root.suffix == ".gz" or root.suffix == ".tgz":
            self._tar = tarfile.open(root)
            self.kind = "tar"
            self._names = [n for n in self._tar.getnames() if self._tar.getmember(n).isfile()]
        elif root.suffix == ".zip":
            self._zip = zipfile.ZipFile(root)
            self.kind = "zip"
            self._names = [n for n in self._zip.namelist() if not n.endswith("/")]
        else:
            raise SystemExit("not a directory, .tar.gz or .zip: %s" % root)
        if self._names:
            first = self._names[0].split("/")[0]
            if all(n.startswith(first + "/") for n in self._names):
                self._prefix = first + "/"

    def read(self, rel: str) -> bytes:
        if self.kind == "dir":
            p = self.root / rel
            return p.read_bytes() if p.is_file() else b""
        name = self._prefix + rel
        if self.kind == "tar":
            try:
                fh = self._tar.extractfile(name)
            except KeyError:
                return b""
            return fh.read() if fh else b""
        try:
            return self._zip.read(name)
        except KeyError:
            return b""

    def exists(self, rel: str) -> bool:
        if self.kind == "dir":
            return (self.root / rel).is_file()
        return (self._prefix + rel) in self._names


def check(manifest: dict, art: Artifact) -> list:
    problems = []
    for entry in manifest.get("entries", []):
        rel = entry["path"]
        cmd = entry.get("command", "")
        token = entry.get("token")
        if not art.exists(rel):
            problems.append("MISSING %s  (%s)" % (rel, cmd))
            continue
        data = art.read(rel)
        if not data:
            problems.append("EMPTY   %s  (%s)" % (rel, cmd))
            continue
        if token:
            try:
                text = data.decode("utf-8", "ignore")
            except Exception:
                text = ""
            if token not in text:
                problems.append("NO TOKEN %r in %s  (%s)" % (token, rel, cmd))
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Every named command must resolve inside the artifact.")
    ap.add_argument("--artifact", default=".", help="unpacked dir, .tar.gz or .zip")
    ap.add_argument("--manifest", default="docs/shipped-commands.json")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    manifest = load_manifest(pathlib.Path(a.manifest))
    art = Artifact(pathlib.Path(a.artifact))
    problems = check(manifest, art)
    n = len(manifest.get("entries", []))
    if a.json:
        print(json.dumps({"artifact": str(a.artifact), "kind": art.kind, "entries": n,
                          "problems": problems, "verdict": "PASS" if not problems else "FAIL"},
                         indent=1, ensure_ascii=False))
    else:
        print("artifact %s (%s), %d entries, %d problems" % (a.artifact, art.kind, n, len(problems)))
        for p in problems:
            print("  " + p)
        print("verdict:", "PASS" if not problems else "FAIL")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
