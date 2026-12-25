"""Minimal GitHub REST client (stdlib only) with an injectable transport."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"


class GitHubError(RuntimeError):
    pass


def urllib_transport(method, url, headers, body):
    req = urllib.request.Request(url, data=body.encode() if body else None,
                                 method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode()
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"message": raw}


class GitHub:
    def __init__(self, repo: str, token: str, transport=urllib_transport):
        self.repo = repo
        self.owner = repo.split("/")[0]
        self.token = token
        self.transport = transport

    def _call(self, method, path, body=None):
        headers = {"Authorization": f"Bearer {self.token}",
                   "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "agy-poller"}
        status, data = self.transport(method, f"{API}{path}", headers,
                                      json.dumps(body) if body is not None else None)
        if status >= 300:
            msg = data.get("message") if isinstance(data, dict) else data
            raise GitHubError(f"{method} {path} -> {status}: {msg}")
        return data

    def comment(self, issue: int, body: str):
        return self._call("POST", f"/repos/{self.repo}/issues/{issue}/comments", {"body": body})

    def react(self, comment_id: int, content: str):
        return self._call("POST", f"/repos/{self.repo}/issues/comments/{comment_id}/reactions",
                          {"content": content})

    def list_issue_comments(self, since: str, max_pages: int = 5):
        """Issue and PR comments created or updated since `since`, oldest first."""
        out = []
        for page in range(1, max_pages + 1):
            q = urllib.parse.urlencode({"since": since, "sort": "created", "direction": "asc",
                                        "per_page": 100, "page": page})
            batch = self._call("GET", f"/repos/{self.repo}/issues/comments?{q}")
            out.extend(batch)
            if len(batch) < 100:
                break
        return out

    def get_issue(self, number: int):
        return self._call("GET", f"/repos/{self.repo}/issues/{number}")

    def default_branch(self) -> str:
        return self._call("GET", f"/repos/{self.repo}")["default_branch"]

    def find_open_pr(self, branch: str):
        q = urllib.parse.urlencode({"head": f"{self.owner}:{branch}", "state": "open"})
        prs = self._call("GET", f"/repos/{self.repo}/pulls?{q}")
        return prs[0] if prs else None

    def create_pr(self, head: str, base: str, title: str, body: str):
        return self._call("POST", f"/repos/{self.repo}/pulls",
                          {"head": head, "base": base, "title": title, "body": body,
                           "maintainer_can_modify": True})
