"""The shipping gate has to fail on a file that is not there.

Two controls, because a gate that only passes is indistinguishable from a gate
that is not looking:

  * positive: against this repository the manifest resolves, so a break in the
    list is visible here rather than in a stranger's terminal;
  * negative: a manifest naming a file that does not exist is refused, and the
    refusal names the path. Without this one, "PASS" would also be printed by a
    gate whose lookup silently returned true.

Added 2026-12-24 after two readers of uibc_core-0.5.10.tar.gz found that a file
we had told them to run was not in the archive.
"""
import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "shipped_commands_check.py"


def run(args, cwd=ROOT):
    return subprocess.run([sys.executable, str(TOOL)] + args, cwd=str(cwd),
                          capture_output=True, text=True, timeout=120)


def test_repository_manifest_resolves():
    r = run(["--artifact", str(ROOT), "--manifest", "docs/shipped-commands.json"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "verdict: PASS" in r.stdout


def test_missing_path_is_refused(tmp_path):
    man = tmp_path / "m.json"
    man.write_text(json.dumps({"version": 1, "entries": [
        {"command": "python tools/does_not_exist.py", "path": "tools/does_not_exist.py"},
        {"command": "python tools/lab_intake.py", "path": "tools/lab_intake.py"},
    ]}), encoding="utf-8")
    r = run(["--artifact", str(ROOT), "--manifest", str(man)])
    assert r.returncode == 1, r.stdout
    assert "MISSING tools/does_not_exist.py" in r.stdout
    # the entry that does resolve must not be reported as a problem
    assert "MISSING tools/lab_intake.py" not in r.stdout


def test_missing_token_is_refused(tmp_path):
    man = tmp_path / "m.json"
    man.write_text(json.dumps({"version": 1, "entries": [
        {"command": "python tools/lab_intake.py", "path": "tools/lab_intake.py",
         "token": "this-string-is-not-in-the-file"},
    ]}), encoding="utf-8")
    r = run(["--artifact", str(ROOT), "--manifest", str(man)])
    assert r.returncode == 1
    assert "NO TOKEN" in r.stdout


def test_archive_without_the_file_is_refused(tmp_path):
    """The 0.5.10 shape: the tarball is well formed, the named file is absent."""
    import tarfile
    src = tmp_path / "src" / "pkg-0.0.0"
    (src / "tools").mkdir(parents=True)
    (src / "tools" / "present.py").write_text("print('ok')\n", encoding="utf-8")
    tgz = tmp_path / "pkg-0.0.0.tar.gz"
    with tarfile.open(tgz, "w:gz") as tf:
        tf.add(str(src), arcname="pkg-0.0.0")
    man = tmp_path / "m.json"
    man.write_text(json.dumps({"version": 1, "entries": [
        {"command": "python tools/present.py", "path": "tools/present.py"},
        {"command": "python tools/anchor_fold_domain_check.py",
         "path": "tools/anchor_fold_domain_check.py"},
    ]}), encoding="utf-8")
    r = run(["--artifact", str(tgz), "--manifest", str(man)])
    assert r.returncode == 1, r.stdout
    assert "MISSING tools/anchor_fold_domain_check.py" in r.stdout
    assert "present.py" not in r.stdout.split("verdict:")[0].replace("tools/present.py, ", "")
