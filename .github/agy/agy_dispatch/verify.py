"""Run the repo's checks as a separate, unprivileged user with a clean env.

The agent's code changes run here, so this process must not see the
workflow's secrets. A separate Unix user cannot read our /proc/<pid>/environ.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass

DEFAULT_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


@dataclass(frozen=True)
class CommandResult:
    command: str
    returncode: int
    output: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def build_argv(command: str, run_as: str | None, path: str = DEFAULT_PATH) -> list[str]:
    env = ["env", "-i", f"PATH={path}", "LANG=C.UTF-8", "CI=true"]
    if run_as:
        return ["sudo", "-n", "-u", run_as, *env, f"HOME=/home/{run_as}",
                "bash", "-c", command]
    return [*env, "bash", "-c", command]


def subprocess_runner(argv: list[str], cwd: str, timeout: int) -> CommandResult:
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                           timeout=timeout, stdin=subprocess.DEVNULL)
        return CommandResult(argv[-1], p.returncode, p.stdout + p.stderr)
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or "") + (e.stderr or "") if isinstance(e.stdout, str) else ""
        return CommandResult(argv[-1], 124, out + f"\n[timed out after {timeout}s]")


def sync_argvs(src: str, dest: str, user: str) -> list[list[str]]:
    """Copy the working tree to a directory the check user owns.

    .git is left out, and gitignored paths (such as build/) are kept on the
    receiving side so incremental builds stay fast between attempts.
    """
    return [
        ["sudo", "-n", "rsync", "-a", "--delete", "--exclude=/.git/",
         "--filter=:- .gitignore", f"{src.rstrip('/')}/", f"{dest.rstrip('/')}/"],
        ["sudo", "-n", "chown", "-R", f"{user}:{user}", dest],
    ]


def run_verify(commands, cwd: str, runner=None, run_as: str | None = None,
               timeout: int = 1200, sync_dir: str | None = None) -> list[CommandResult]:
    if not commands:
        return []
    runner = runner or subprocess_runner
    results = []
    if sync_dir and run_as:
        for argv in sync_argvs(cwd, sync_dir, run_as):
            r = runner(argv, "/", timeout)
            if not r.ok:
                return [CommandResult("sync workspace", r.returncode, r.output)]
        cwd = sync_dir
    for cmd in commands:
        r = runner(build_argv(cmd, run_as), cwd, timeout)
        results.append(r)
        if not r.ok:
            break
    return results
