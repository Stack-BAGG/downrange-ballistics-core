import subprocess

import pytest

from agy_poller.gitops import NO_HOOKS, Git, GitError, branch_name, prepare_worktree, remove_worktree


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout


@pytest.fixture
def origin(tmp_path):
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(seed)], check=True)
    (seed / "a.txt").write_text("a")
    git(seed, "add", "a.txt")
    git(seed, "-c", "user.name=t", "-c", "user.email=t@x", "commit", "-q", "-m", "init")
    git(seed, "push", "-q", "origin", "HEAD:main")
    return origin


def test_branch_name():
    assert branch_name("agy/issue-", 12) == "agy/issue-12"


def test_prepare_worktree_new_branch_from_base(tmp_path, origin):
    wt = prepare_worktree(str(origin), tmp_path / "clone", tmp_path / "wt", "agy/issue-1", "main")
    assert (wt / "a.txt").read_text() == "a"
    assert git(wt, "rev-parse", "--abbrev-ref", "HEAD").strip() == "agy/issue-1"


def test_prepare_worktree_reuses_remote_branch(tmp_path, origin):
    wt = prepare_worktree(str(origin), tmp_path / "clone", tmp_path / "wt", "agy/issue-2", "main")
    (wt / "b.txt").write_text("b")
    g = Git(str(wt))
    g.commit("b")
    g.push("agy/issue-2")
    remove_worktree(tmp_path / "clone", wt)
    assert not wt.exists()
    wt2 = prepare_worktree(str(origin), tmp_path / "clone", tmp_path / "wt", "agy/issue-2", "main")
    assert (wt2 / "b.txt").read_text() == "b"


def test_changed_files_includes_untracked_and_renames(tmp_path, origin):
    wt = prepare_worktree(str(origin), tmp_path / "clone", tmp_path / "wt", "b", "main")
    (wt / "new.txt").write_text("n")
    git(wt, "mv", "a.txt", "moved.txt")
    assert sorted(Git(str(wt)).changed_files()) == ["a.txt", "moved.txt", "new.txt"]


def test_show_file_reads_from_ref(tmp_path, origin):
    prepare_worktree(str(origin), tmp_path / "clone", tmp_path / "wt", "b", "main")
    assert Git(str(tmp_path / "clone")).show_file("origin/main", "a.txt") == "a"
    assert Git(str(tmp_path / "clone")).show_file("origin/main", "missing.txt") is None


class FakeRunner:
    def __init__(self):
        self.calls = []

    def __call__(self, args, cwd, env=None):
        self.calls.append(tuple(args))
        return (0, "")


def test_commit_and_push_disable_hooks_and_never_force():
    r = FakeRunner()
    g = Git("/w", r)
    g.commit("m")
    g.push("b")
    for call in r.calls:
        if "commit" in call or "push" in call:
            assert NO_HOOKS in call
        assert "--force" not in call and "-f" not in call


def test_errors_raise():
    def runner(args, cwd, env=None):
        return (1, "boom")

    with pytest.raises(GitError):
        Git("/w", runner).commit("m")
