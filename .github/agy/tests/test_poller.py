"""Poller end to end: real local git repos, fake GitHub API and fake agy."""
import json
import subprocess
from pathlib import Path

import pytest

from agy_poller.config import PollerConfig
from agy_poller.poller import Poller
from agy_poller.state import State
from agy_poller.trigger import BOT_MARKER
from agy_poller.verify import CommandResult

REPO = "Stack-BAGG/core"
AGY_TOML = 'verify = ["make test"]\nmax_attempts = 2\n'


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout


@pytest.fixture
def origin(tmp_path):
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(seed)], check=True)
    (seed / ".github" / "agy").mkdir(parents=True)
    (seed / ".github" / "agy" / "agy.toml").write_text(AGY_TOML)
    (seed / "README.md").write_text("hi")
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "init")
    git(seed, "push", "-q", "origin", "HEAD:main")
    return origin


class FakeGH:
    def __init__(self, comments, issue_author="bakerb15", open_prs=()):
        self.comments = comments
        self.issue_author = issue_author
        self.open_prs = list(open_prs)
        self.posted = []
        self.reactions = []
        self.prs = []
        self.since = []

    def list_issue_comments(self, since):
        self.since.append(since)
        return self.comments

    def get_issue(self, n):
        return {"number": n, "title": "Add drag", "body": "Use G7",
                "user": {"login": self.issue_author}}

    def default_branch(self):
        return "main"

    def react(self, cid, content):
        self.reactions.append((cid, content))

    def comment(self, n, body):
        self.posted.append((n, body))

    def find_open_pr(self, branch):
        return self.open_prs[0] if self.open_prs else None

    def create_pr(self, head, base, title, body):
        self.prs.append((head, base, title, body))
        return {"html_url": "https://github.com/Stack-BAGG/core/pull/9", "number": 9}


def comment(cid=11, body="/agy add a drag file", login="bakerb15"):
    return {"id": cid, "body": body, "user": {"login": login, "type": "User"},
            "issue_url": f"https://api.github.com/repos/{REPO}/issues/4"}


class FakeAgy:
    """Writes a file in the worktree like the agent would."""

    def __init__(self, files=None, status="SUCCESS"):
        self.files = files or {"drag.txt": "G7"}
        self.status = status
        self.calls = []

    def __call__(self, argv, cwd, timeout, env):
        self.calls.append(argv)
        for rel, text in self.files.items():
            p = Path(cwd) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        return 0, json.dumps({"conversation_id": "conv1", "status": self.status,
                              "response": "Added drag.",
                              "usage": {"input_tokens": 1000, "output_tokens": 100}})


def make(tmp_path, origin, gh, agy, verify_results=None, dry_run=False, state=None):
    cfg = PollerConfig(repos=(REPO,), allowed_users=("bakerb15",), work_dir=tmp_path / "work",
                       job_timeout_minutes=10)
    results = list(verify_results or [[CommandResult("make test", 0, "")]])
    st = state or State.load(tmp_path / "state.json")
    return Poller(cfg, state=st, gh_factory=lambda repo: gh,
                  clone_url=lambda repo: str(origin), agy_runner=agy,
                  verify=lambda commands, cwd, timeout: results.pop(0),
                  now=lambda: "2026-12-25T21:00:00Z", dry_run=dry_run,
                  log=lambda msg: None), st


def seeded_state(tmp_path):
    st = State.load(tmp_path / "state.json")
    st.set_last_poll(REPO, "2026-12-25T20:00:00Z")
    return st


def test_first_poll_only_sets_baseline(tmp_path, origin):
    gh, agy = FakeGH([comment()]), FakeAgy()
    p, st = make(tmp_path, origin, gh, agy)
    p.poll_once()
    assert agy.calls == [] and gh.posted == []
    assert st.last_poll(REPO) == "2026-12-25T21:00:00Z"


def test_new_comment_opens_pr(tmp_path, origin):
    gh, agy = FakeGH([comment()]), FakeAgy()
    p, st = make(tmp_path, origin, gh, agy, state=seeded_state(tmp_path))
    p.poll_once()
    assert gh.reactions == [(11, "eyes")]
    assert "drag.txt" in git(origin, "ls-tree", "--name-only", "agy/issue-4")
    assert gh.prs and gh.prs[0][:2] == ("agy/issue-4", "main")
    assert gh.prs[0][3].startswith("Closes #4")
    final = gh.posted[-1][1]
    assert final.startswith(BOT_MARKER) and "pull/9" in final
    assert st.seen(REPO, 11)
    # the worktree is cleaned up
    assert not any((tmp_path / "work" / "worktrees").glob("*"))


def test_same_comment_not_run_twice(tmp_path, origin):
    gh, agy = FakeGH([comment()]), FakeAgy()
    p, st = make(tmp_path, origin, gh, agy, state=seeded_state(tmp_path))
    p.poll_once()
    p.poll_once()
    assert len(agy.calls) == 1


def test_stranger_comment_is_skipped_quietly(tmp_path, origin):
    gh, agy = FakeGH([comment(login="mallory")]), FakeAgy()
    p, st = make(tmp_path, origin, gh, agy, state=seeded_state(tmp_path))
    p.poll_once()
    assert agy.calls == [] and gh.posted == [] and st.seen(REPO, 11)


def test_dry_run_changes_nothing(tmp_path, origin):
    gh, agy = FakeGH([comment()]), FakeAgy()
    p, st = make(tmp_path, origin, gh, agy, dry_run=True, state=seeded_state(tmp_path))
    p.poll_once()
    assert agy.calls == [] and gh.posted == [] and gh.reactions == []
    assert not st.seen(REPO, 11)
    assert st.last_poll(REPO) == "2026-12-25T20:00:00Z"


def test_failed_checks_retry_with_conversation(tmp_path, origin):
    gh, agy = FakeGH([comment()]), FakeAgy()
    fail = [CommandResult("make test", 2, "assert failed")]
    ok = [CommandResult("make test", 0, "")]
    p, _ = make(tmp_path, origin, gh, agy, verify_results=[fail, ok],
                state=seeded_state(tmp_path))
    p.poll_once()
    assert len(agy.calls) == 2
    second = agy.calls[1]
    assert second[second.index("--conversation") + 1] == "conv1"
    assert "assert failed" in second[2]
    assert "Checks passed after 2" in gh.posted[-1][1]


def test_protected_change_blocks_push(tmp_path, origin):
    gh = FakeGH([comment()])
    agy = FakeAgy(files={".github/workflows/evil.yml": "x"})
    p, _ = make(tmp_path, origin, gh, agy, state=seeded_state(tmp_path))
    p.poll_once()
    assert "agy/issue-4" not in git(origin, "branch", "--list")
    assert "nothing was pushed" in gh.posted[-1][1]


def test_existing_pr_gets_new_commits(tmp_path, origin):
    gh = FakeGH([comment()], open_prs=[{"html_url": "https://github.com/x/pull/3"}])
    p, _ = make(tmp_path, origin, gh, FakeAgy(), state=seeded_state(tmp_path))
    p.poll_once()
    assert gh.prs == [] and "Pushed new commits" in gh.posted[-1][1]


def test_agy_failure_is_reported(tmp_path, origin):
    gh = FakeGH([comment()])
    p, st = make(tmp_path, origin, gh, FakeAgy(files={}, status="ERROR"),
                 state=seeded_state(tmp_path))
    p.poll_once()
    assert "ERROR" in gh.posted[-1][1]
    assert st.seen(REPO, 11)


def test_repo_without_agy_toml_is_refused(tmp_path, origin):
    seed = tmp_path / "seed"
    git(seed, "rm", "-q", "-r", ".github")
    git(seed, "commit", "-q", "-m", "drop config")
    git(seed, "push", "-q", "origin", "HEAD:main")
    gh, agy = FakeGH([comment()]), FakeAgy()
    p, _ = make(tmp_path, origin, gh, agy, state=seeded_state(tmp_path))
    p.poll_once()
    assert agy.calls == []
    assert "not set up" in gh.posted[-1][1]


def test_issue_text_left_out_for_untrusted_author(tmp_path, origin):
    gh, agy = FakeGH([comment()], issue_author="stranger"), FakeAgy()
    p, _ = make(tmp_path, origin, gh, agy, state=seeded_state(tmp_path))
    p.poll_once()
    assert "Use G7" not in agy.calls[0][2]
