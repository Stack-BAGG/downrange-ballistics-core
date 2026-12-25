"""Git: one blobless clone per repo, one worktree per job. Never force, no hooks."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

# Hooks in a worktree could be planted by code that ran during the checks.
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
        self.cwd = str(cwd)
        self.run = runner

    def ok(self, *args) -> str:
        code, out = self.run(list(args), self.cwd)
        if code != 0:
            raise GitError(f"git {' '.join(args[:3])} failed: {out[-2000:]}")
        return out

    def changed_files(self) -> list[str]:
        out = self.ok("status", "--porcelain", "--untracked-files=all")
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

    def show_file(self, ref: str, path: str) -> str | None:
        code, out = self.run(["show", f"{ref}:{path}"], self.cwd)
        return out if code == 0 else None

    def remote_branch_exists(self, branch: str) -> bool:
        code, _ = self.run(["ls-remote", "--exit-code", "--heads", "origin", branch], self.cwd)
        return code == 0

    def commit(self, message: str) -> None:
        self.ok("add", "-A")
        self.ok("-c", NO_HOOKS, "commit", "-q", "-m", message)

    def push(self, branch: str) -> None:
        self.ok("-c", NO_HOOKS, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")


def ensure_clone(url: str, clone_dir: Path, runner=subprocess_git) -> Git:
    clone_dir = Path(clone_dir)
    if (clone_dir / ".git").exists():
        g = Git(clone_dir, runner)
        g.ok("fetch", "-q", "--prune", "origin")
        return g
    clone_dir.parent.mkdir(parents=True, exist_ok=True)
    code, out = runner(["clone", "-q", "--filter=blob:none", url, str(clone_dir)],
                       str(clone_dir.parent))
    if code != 0:
        raise GitError(f"git clone failed: {out[-2000:]}")
    return Git(clone_dir, runner)


def prepare_worktree(url: str, clone_dir, wt_dir, branch: str, base: str,
                     runner=subprocess_git) -> Path:
    """Fresh worktree on `branch`, continuing the remote branch if it exists."""
    g = ensure_clone(url, Path(clone_dir), runner)
    remove_worktree(clone_dir, wt_dir, runner)
    if g.remote_branch_exists(branch):
        g.ok("fetch", "-q", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
        start = f"origin/{branch}"
    else:
        start = f"origin/{base}"
    Path(wt_dir).parent.mkdir(parents=True, exist_ok=True)
    g.ok("worktree", "add", "-q", "-B", branch, str(wt_dir), start)
    return Path(wt_dir)


def remove_worktree(clone_dir, wt_dir, runner=subprocess_git) -> None:
    g = Git(clone_dir, runner)
    if Path(wt_dir).exists():
        g.run(["worktree", "remove", "--force", str(wt_dir)], g.cwd)
        shutil.rmtree(wt_dir, ignore_errors=True)
    g.run(["worktree", "prune"], g.cwd)
