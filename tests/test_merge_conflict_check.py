"""A merge check must never report "clean" because it could not read the answer.

`git merge-tree --write-tree` arrived in git 2.38. Before that, asking for it prints
`usage: git merge-tree <base-tree> <branch1> <branch2>` and exits non-zero with no
path lines, and the old `conflict_paths()` walked the (empty) remainder of that
output and returned `[]` -- which is exactly what a clean merge returns. On the
machine this repository is reviewed on (git 2.34.1) a real textual conflict was
therefore reported as "no conflicts", and four tests in test_merge_main.py were red
for that reason alone.

The fix has two halves, and both are tested here: use the modern form when the git
has it, and answer the same question with a trial merge in its own worktree when it
does not. An answer that cannot be read raises; it never becomes an empty list.
"""
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import merge_main as M  # noqa: E402

pytestmark = pytest.mark.skipif(
    subprocess.run(["git", "--version"], capture_output=True).returncode != 0,
    reason="no git")


def _git(cwd, *args):
    r = subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, (args, r.stdout, r.stderr)
    return (r.stdout or "") + (r.stderr or "")


def _repo(tmp_path, conflicted=("docs/parity-board.html",), clean=()):
    """A repo with `other` diverged from `work`: `conflicted` clash, `clean` does not."""
    root = str(tmp_path / "repo")
    os.makedirs(root)
    _git(root, "init", "-q", "-b", "work")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "commit.gpgsign", "false")
    for path in tuple(conflicted) + tuple(clean):
        os.makedirs(os.path.join(root, os.path.dirname(path)), exist_ok=True)
        _write(os.path.join(root, path), "base\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "checkout", "-q", "-b", "other")
    for path in tuple(conflicted) + tuple(clean):
        _write(os.path.join(root, path), "theirs\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "theirs")
    _git(root, "checkout", "-q", "work")
    for path in conflicted:
        _write(os.path.join(root, path), "ours\n")
    # `clean` is left at the base on our side: only the other side moves it.
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--allow-empty", "-m", "ours")
    return root


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def test_the_installed_git_is_probed_and_the_answer_is_a_bool():
    # Not asserting True: this test has to hold on 2.34 as well as on 2.38+.
    assert isinstance(M.supports_write_tree(), bool)


def test_a_real_conflict_is_named_on_this_git(tmp_path):
    root = _repo(tmp_path)
    assert M.conflict_paths("other", cwd=root) == ["docs/parity-board.html"]


def test_a_clean_merge_is_an_empty_list(tmp_path):
    root = _repo(tmp_path, conflicted=(), clean=("docs/parity-board.html",))
    assert M.conflict_paths("other", cwd=root) == []


def test_the_fallback_names_the_same_paths(monkeypatch, tmp_path):
    # The trial-merge path is the one old gits take; force it here whatever this
    # git is, so the fallback cannot rot untested on a modern machine.
    monkeypatch.setattr(M, "supports_write_tree", lambda cwd=None: False)
    root = _repo(tmp_path)
    assert M.conflict_paths("other", cwd=root) == ["docs/parity-board.html"]


def test_the_fallback_leaves_the_worktree_alone(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "supports_write_tree", lambda cwd=None: False)
    root = _repo(tmp_path)
    before = _git(root, "status", "--porcelain")
    assert M.conflict_paths("other", cwd=root) == ["docs/parity-board.html"]
    assert _git(root, "status", "--porcelain") == before
    assert "docs/parity-board.html" in _git(root, "ls-files")
    # And no worktree of the tool's own is left registered behind.
    assert "merge-main-" not in _git(root, "worktree", "list", "--porcelain")


def test_the_fallback_leaves_no_conflict_markers(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "supports_write_tree", lambda cwd=None: False)
    root = _repo(tmp_path)
    M.conflict_paths("other", cwd=root)
    body = open(os.path.join(root, "docs/parity-board.html"), encoding="utf-8").read()
    assert "<<<<<<<" not in body


def test_the_usage_answer_is_not_read_as_clean(monkeypatch, tmp_path):
    """The round-91 bug itself: git 2.34's usage line must not become [].

    Simulated by making the modern form look supported and then having the answer
    come back as the usage text with a non-zero status.
    """
    root = _repo(tmp_path)

    def fake_git(args, cwd=None):
        if "--write-tree" in args:
            return 129, "usage: git merge-tree <base-tree> <branch1> <branch2>\n"
        return real_git(args, cwd)

    real_git = M.git
    monkeypatch.setattr(M, "supports_write_tree", lambda cwd=None: True)
    monkeypatch.setattr(M, "git", fake_git)
    with pytest.raises(SystemExit) as caught:
        M.conflict_paths("other", cwd=root)
    assert "usage: git merge-tree" in str(caught.value)
    # and, crucially, it did not answer "clean"
    assert caught.value.code != 0


def test_an_unreadable_failure_raises_rather_than_guessing(monkeypatch, tmp_path):
    root = _repo(tmp_path)

    def fake_git(args, cwd=None):
        if args[:2] == ["merge", "--no-commit"]:
            return 128, "fatal: refusing to merge unrelated histories\n"
        return real_git(args, cwd)

    real_git = M.git
    monkeypatch.setattr(M, "supports_write_tree", lambda cwd=None: False)
    monkeypatch.setattr(M, "git", fake_git)
    with pytest.raises(SystemExit) as caught:
        M.conflict_paths("other", cwd=root)
    assert "unrelated histories" in str(caught.value)


def test_a_revision_that_does_not_exist_is_an_error_not_an_empty_list(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "supports_write_tree", lambda cwd=None: False)
    root = _repo(tmp_path)
    with pytest.raises(SystemExit):
        M.conflict_paths("no-such-branch", cwd=root)
