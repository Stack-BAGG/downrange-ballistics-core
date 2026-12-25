import json

import pytest

from agy_poller.github_api import GitHub, GitHubError


class FakeTransport:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, method, url, headers, body):
        self.requests.append((method, url, headers, json.loads(body) if body else None))
        return self.replies.pop(0)


def test_comment_posts_to_issue():
    t = FakeTransport([(201, {"id": 1})])
    GitHub("o/r", "tok", transport=t).comment(7, "hi")
    method, url, headers, body = t.requests[0]
    assert method == "POST" and url.endswith("/repos/o/r/issues/7/comments")
    assert headers["Authorization"] == "Bearer tok"
    assert body == {"body": "hi"}


def test_list_issue_comments_since_and_paginates():
    page1 = [{"id": i} for i in range(100)]
    t = FakeTransport([(200, page1), (200, [{"id": 100}])])
    got = GitHub("o/r", "tok", transport=t).list_issue_comments("2026-12-25T00:00:00Z")
    assert len(got) == 101
    assert "since=2026-12-25T00%3A00%3A00Z" in t.requests[0][1]
    assert "page=2" in t.requests[1][1]


def test_get_issue_and_default_branch():
    t = FakeTransport([(200, {"number": 3}), (200, {"default_branch": "main"})])
    gh = GitHub("o/r", "tok", transport=t)
    assert gh.get_issue(3)["number"] == 3
    assert gh.default_branch() == "main"


def test_find_open_pr_by_head():
    t = FakeTransport([(200, [{"html_url": "https://pr/1", "number": 1}])])
    assert GitHub("o/r", "tok", transport=t).find_open_pr("agy/issue-7")["number"] == 1
    assert "head=o%3Aagy%2Fissue-7" in t.requests[0][1]


def test_create_pr():
    t = FakeTransport([(201, {"html_url": "https://pr/2", "number": 2})])
    GitHub("o/r", "tok", transport=t).create_pr("agy/issue-7", "main", "T", "B")
    assert t.requests[0][3] == {"head": "agy/issue-7", "base": "main", "title": "T",
                                "body": "B", "maintainer_can_modify": True}


def test_react_to_comment():
    t = FakeTransport([(201, {})])
    GitHub("o/r", "tok", transport=t).react(99, "eyes")
    assert t.requests[0][1].endswith("/repos/o/r/issues/comments/99/reactions")


def test_errors_raise():
    t = FakeTransport([(403, {"message": "nope"})])
    with pytest.raises(GitHubError):
        GitHub("o/r", "tok", transport=t).comment(1, "x")
