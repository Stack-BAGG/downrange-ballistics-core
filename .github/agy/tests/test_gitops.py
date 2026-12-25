import pytest

from agy_dispatch.gitops import Git, GitError, branch_name


class FakeRunner:
    def __init__(self, responses=None):
        self.calls = []
        self.responses = responses or {}

    def __call__(self, args, cwd, env=None):
        self.calls.append(tuple(args))
        key = " ".join(args)
        for prefix, resp in self.responses.items():
            if key.startswith(prefix):
                return resp
        return (0, "")


def test_branch_name():
    assert branch_name("agy/issue-", 12) == "agy/issue-12"


def test_changed_files_parses_porcelain_including_untracked_and_renames():
    r = FakeRunner({"status --porcelain": (0, " M src/a.cpp\n?? new.txt\nR  old.md -> docs/new.md\n")})
    assert Git("/w", r).changed_files() == ["src/a.cpp", "new.txt", "docs/new.md", "old.md"]


def test_checkout_issue_branch_reuses_remote_branch():
    r = FakeRunner({"ls-remote --exit-code --heads origin agy/issue-3": (0, "abc\trefs/heads/agy/issue-3")})
    Git("/w", r).checkout_issue_branch("agy/issue-3", base="main")
    assert ("fetch", "origin", "agy/issue-3") in r.calls
    assert ("checkout", "-B", "agy/issue-3", "origin/agy/issue-3") in r.calls


def test_checkout_issue_branch_creates_from_base():
    r = FakeRunner({"ls-remote --exit-code --heads origin agy/issue-3": (2, "")})
    Git("/w", r).checkout_issue_branch("agy/issue-3", base="main")
    assert ("checkout", "-B", "agy/issue-3", "origin/main") in r.calls


def test_push_never_forces_and_uses_token_header_not_url():
    r = FakeRunner()
    Git("/w", r).push("agy/issue-3", token="t0k")
    push = [c for c in r.calls if "push" in c][0]
    assert "--force" not in push and "-f" not in push
    assert not any("t0k" in part for part in push if part.startswith("https://"))


def test_errors_raise():
    r = FakeRunner({"-c core.hooksPath=/dev/null commit": (1, "nothing")})
    with pytest.raises(GitError):
        Git("/w", r).commit("msg", author="bot <b@x>")


def test_commit_and_push_disable_repo_hooks():
    # Files written during the checks must not be able to run code with our token.
    r = FakeRunner()
    g = Git("/w", r)
    g.commit("m", author="bot <b@x>")
    g.push("b", token="t")
    for call in r.calls:
        if "commit" in call or "push" in call:
            assert "core.hooksPath=/dev/null" in call
