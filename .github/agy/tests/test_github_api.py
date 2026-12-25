import json

from agy_dispatch.github_api import GitHub


class FakeTransport:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, method, url, headers, body):
        self.requests.append((method, url, headers, json.loads(body) if body else None))
        return self.replies.pop(0)


def test_comment_posts_to_issue():
    t = FakeTransport([(201, {"id": 1, "html_url": "u"})])
    GitHub("o/r", "tok", transport=t).comment(7, "hi")
    method, url, headers, body = t.requests[0]
    assert method == "POST" and url.endswith("/repos/o/r/issues/7/comments")
    assert headers["Authorization"] == "Bearer tok"
    assert body == {"body": "hi"}


def test_find_open_pr_by_head():
    t = FakeTransport([(200, [{"html_url": "https://pr/1", "number": 1}])])
    pr = GitHub("o/r", "tok", transport=t).find_open_pr("agy/issue-7")
    assert pr["number"] == 1
    assert "head=o%3Aagy%2Fissue-7" in t.requests[0][1]


def test_find_open_pr_none():
    t = FakeTransport([(200, [])])
    assert GitHub("o/r", "tok", transport=t).find_open_pr("b") is None


def test_create_pr():
    t = FakeTransport([(201, {"html_url": "https://pr/2", "number": 2})])
    pr = GitHub("o/r", "tok", transport=t).create_pr("agy/issue-7", "main", "T", "B")
    assert pr["number"] == 2
    assert t.requests[0][3] == {"head": "agy/issue-7", "base": "main", "title": "T",
                                "body": "B", "maintainer_can_modify": True}


def test_react_to_comment():
    t = FakeTransport([(201, {})])
    GitHub("o/r", "tok", transport=t).react(99, "eyes")
    assert t.requests[0][1].endswith("/repos/o/r/issues/comments/99/reactions")


def test_bot_identity():
    t = FakeTransport([(200, {"id": 41898282})])
    ident = GitHub("o/r", "tok", transport=t).bot_identity("my-app")
    assert ident == "my-app[bot] <41898282+my-app[bot]@users.noreply.github.com>"


def test_errors_raise():
    import pytest
    from agy_dispatch.github_api import GitHubError
    t = FakeTransport([(403, {"message": "nope"})])
    with pytest.raises(GitHubError):
        GitHub("o/r", "tok", transport=t).comment(1, "x")
