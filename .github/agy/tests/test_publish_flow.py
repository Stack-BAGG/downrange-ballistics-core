"""End-to-end publish against a real local git repo and a fake GitHub API."""
import json
import subprocess

import pytest

from agy_dispatch import cli
from agy_dispatch.github_api import GitHub


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout


class FakeTransport:
    def __init__(self, open_prs=()):
        self.open_prs = list(open_prs)
        self.requests = []

    def __call__(self, method, url, headers, body):
        data = json.loads(body) if body else None
        self.requests.append((method, url, data))
        if "/users/" in url:
            return 200, {"id": 123}
        if method == "GET" and "/pulls" in url:
            return 200, self.open_prs
        if method == "POST" and url.endswith("/pulls"):
            return 201, {"html_url": "https://github.com/o/r/pull/9", "number": 9}
        return 201, {"id": 1}


@pytest.fixture
def repo(tmp_path):
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True)
    git(work, "-c", "user.name=t", "-c", "user.email=t@x", "commit", "-q",
        "--allow-empty", "-m", "init")
    git(work, "push", "-q", "origin", "HEAD:main")
    return origin, work


def setup_files(tmp_path):
    cfg = tmp_path / "agy.toml"
    cfg.write_text('allowed_users = ["bakerb15"]\n')
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"issue_number": 4, "comment_id": 1, "instruction": "x",
                                 "include_issue_text": True, "title": "Add drag",
                                 "body": "", "branch": "agy/issue-4"}))
    result = tmp_path / "result.json"
    result.write_text(json.dumps({"text": "Added drag.", "attempts": 1, "verified": True,
                                  "stop_reason": "UNSPECIFIED",
                                  "usage": {"prompt": 1000, "cached": 0, "output": 100,
                                            "thoughts": 0}, "checks": []}))
    return cfg, state, result


def run_publish(monkeypatch, tmp_path, work, transport):
    cfg, state, result = setup_files(tmp_path)
    monkeypatch.setenv("GH_TOKEN", "tok")
    monkeypatch.setattr(cli, "_gh", lambda repo: GitHub(repo, "tok", transport=transport))
    return cli.main(["publish", "--state", str(state), "--config", str(cfg),
                     "--result", str(result), "--workspace", str(work), "--repo", "o/r",
                     "--base", "main", "--run-url", "https://run", "--app-slug", "agy-bot"])


def test_new_change_is_pushed_and_pr_opened(monkeypatch, tmp_path, repo):
    origin, work = repo
    cli.Git(str(work)).checkout_issue_branch("agy/issue-4", base="main")
    (work / "drag.txt").write_text("G7")
    t = FakeTransport()
    assert run_publish(monkeypatch, tmp_path, work, t) == 0
    assert "drag.txt" in git(origin, "ls-tree", "--name-only", "agy/issue-4")
    author = git(origin, "log", "-1", "--format=%an <%ae>", "agy/issue-4").strip()
    assert author == "agy-bot[bot] <123+agy-bot[bot]@users.noreply.github.com>"
    pr_posts = [r for r in t.requests if r[0] == "POST" and r[1].endswith("/pulls")]
    assert pr_posts and pr_posts[0][2]["body"].startswith("Closes #4")
    comment = [r for r in t.requests if r[1].endswith("/issues/4/comments")][-1][2]["body"]
    assert "pull/9" in comment


def test_existing_pr_is_reused(monkeypatch, tmp_path, repo):
    origin, work = repo
    cli.Git(str(work)).checkout_issue_branch("agy/issue-4", base="main")
    (work / "a.txt").write_text("1")
    t = FakeTransport(open_prs=[{"html_url": "https://github.com/o/r/pull/3", "number": 3}])
    run_publish(monkeypatch, tmp_path, work, t)
    assert not [r for r in t.requests if r[0] == "POST" and r[1].endswith("/pulls")]
    comment = [r for r in t.requests if r[1].endswith("/issues/4/comments")][-1][2]["body"]
    assert "Pushed new commits" in comment and "pull/3" in comment


def test_protected_change_blocks_push(monkeypatch, tmp_path, repo):
    origin, work = repo
    cli.Git(str(work)).checkout_issue_branch("agy/issue-4", base="main")
    (work / ".github").mkdir()
    (work / ".github" / "evil.yml").write_text("x")
    t = FakeTransport()
    run_publish(monkeypatch, tmp_path, work, t)
    heads = git(origin, "branch", "--list")
    assert "agy/issue-4" not in heads
    comment = [r for r in t.requests if r[1].endswith("/issues/4/comments")][-1][2]["body"]
    assert "nothing was pushed" in comment


def test_no_changes_just_comments(monkeypatch, tmp_path, repo):
    origin, work = repo
    t = FakeTransport()
    run_publish(monkeypatch, tmp_path, work, t)
    comment = [r for r in t.requests if r[1].endswith("/issues/4/comments")][-1][2]["body"]
    assert "no file changes" in comment
