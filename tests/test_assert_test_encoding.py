"""#958: the encoding ratchet must count the right calls and fail above budget."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _tool():
    spec = importlib.util.spec_from_file_location(
        "assert_test_encoding", ROOT / "tools" / "assert_test_encoding.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_detects_unencoded_text_mode_calls_and_ignores_encoded_or_binary():
    source = '''
import subprocess
import subprocess as sp
from subprocess import check_output
subprocess.run(["x"], text=True)
sp.Popen(["x"], universal_newlines=True)
check_output(["x"], text=True)
subprocess.run(["x"], text=True, encoding="utf-8")
subprocess.run(["x"], text=False)
subprocess.run(["x"], text=True, encoding=None)
'''
    findings = _tool()._source_findings(source, "demo.py")
    assert [f["line"] for f in findings] == [5, 6, 7, 10]


def test_budget_fails_above_limit_and_passes_at_limit(tmp_path, capsys):
    tool = _tool()
    (tmp_path / "one.py").write_text(
        "import subprocess\nsubprocess.run(['x'], text=True)\nsubprocess.run(['y'], text=True)\n",
        encoding="utf-8")
    assert tool.main(["--max", "1", str(tmp_path)]) == 1
    assert "FAIL encoding ratchet" in capsys.readouterr().err
    assert tool.main(["--max", "2", str(tmp_path)]) == 0
    assert "unencoded text-mode subprocess calls: 2 in 1 files (budget 2)" in capsys.readouterr().out


def test_repository_budget_is_the_documented_post_fix_baseline():
    tool = _tool()
    findings = tool.scan_paths([str(ROOT / "tests")])
    assert len(findings) == 196, len(findings)
