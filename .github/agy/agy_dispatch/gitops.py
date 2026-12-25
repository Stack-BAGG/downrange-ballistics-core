"""Small git wrapper. Pushes authenticate with a header, never a URL or config."""
from __future__ import annotations

import base64
import os
import subprocess


# Hooks in .git/hooks could be planted by code that ran during the checks.
NO_HOOKS = "core.hooksPath=/dev/null"


class GitError(RuntimeError):
    pass


def branch_name(prefix: str, issue_number: int) -> str:
    return f"{prefix}{issue_number}"


def subprocess_git(args, cwd, env=None):
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env)
    return p.returncode, p.stdout + p.stderr


class Git:
    def __init__(self, cwd: str, runner=subprocess_git):
        self.cwd = cwd
        self.run = runner

    def _ok(self, *args, env=None) -> str:
        code, out = self.run(list(args), self.cwd, env)
        if code != 0:
            raise GitError(f"git {' '.join(args[:2])} failed: {out[-2000:]}")
        return out

    def checkout_issue_branch(self, branch: str, base: str) -> None:
        code, _ = self.run(["ls-remote", "--exit-code", "--heads", "origin", branch], self.cwd)
        if code == 0:
            self._ok("fetch", "origin", branch)
            self._ok("checkout", "-B", branch, f"origin/{branch}")
        else:
            self._ok("checkout", "-B", branch, f"origin/{base}")

    def changed_files(self) -> list[str]:
        out = self._ok("status", "--porcelain", "--untracked-files=all")
        files = []
        for line in out.splitlines():
            if len(line) < 4:
                continue
            entry = line[3:]
            if " -> " in entry:
                old, new = entry.split(" -> ", 1)
                files += [new, old]
            else:
                files.append(entry)
        return files

    def commit(self, message: str, author: str) -> None:
        name, _, email = author.partition(" <")
        email = email.rstrip(">")
        env = {**os.environ, "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email,
               "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": email}
        self._ok("add", "-A")
        self._ok("-c", NO_HOOKS, "commit", "-m", message, env=env)

    def push(self, branch: str, token: str) -> None:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        self._ok("-c", NO_HOOKS,
                 "-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {basic}",
                 "push", "origin", f"HEAD:refs/heads/{branch}")
