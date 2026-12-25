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
                   "User-Agent": "agy-dispatch"}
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

    def find_open_pr(self, branch: str):
        q = urllib.parse.urlencode({"head": f"{self.owner}:{branch}", "state": "open"})
        prs = self._call("GET", f"/repos/{self.repo}/pulls?{q}")
        return prs[0] if prs else None

    def create_pr(self, head: str, base: str, title: str, body: str):
        return self._call("POST", f"/repos/{self.repo}/pulls",
                          {"head": head, "base": base, "title": title, "body": body,
                           "maintainer_can_modify": True})

    def bot_identity(self, app_slug: str) -> str:
        login = f"{app_slug}[bot]"
        user = self._call("GET", f"/users/{urllib.parse.quote(login)}")
        return f"{login} <{user['id']}+{login}@users.noreply.github.com>"
