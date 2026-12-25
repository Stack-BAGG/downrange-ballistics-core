"""Run the repo's checks in the worktree with a minimal environment."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass

DEFAULT_PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"


@dataclass(frozen=True)
class CommandResult:
    command: str
    returncode: int
    output: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def build_argv(command: str, path: str = DEFAULT_PATH, home: str | None = None) -> list[str]:
    home = home or os.path.expanduser("~")
    return ["env", "-i", f"PATH={path}", f"HOME={home}", "LANG=en_US.UTF-8", "CI=true",
            "bash", "-c", command]


def subprocess_runner(argv, cwd, timeout) -> CommandResult:
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
        return CommandResult(argv[-1], p.returncode, p.stdout + p.stderr)
    except subprocess.TimeoutExpired:
        return CommandResult(argv[-1], 124, f"[timed out after {timeout}s]")


def run_verify(commands, cwd: str, runner=None, timeout: int = 1200) -> list[CommandResult]:
    if not commands:
        return []
    runner = runner or subprocess_runner
    results = []
    for cmd in commands:
        r = runner(build_argv(cmd), cwd, timeout)
        results.append(r)
        if not r.ok:
            break
    return results
