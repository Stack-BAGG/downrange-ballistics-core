"""Run the Antigravity CLI headless (`agy -p`) and read its JSON result.

Headless runs use the CLI's saved sign-in (macOS Keychain), so jobs count
against the signed-in Google plan, not an API key.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass

# Never hand these to the agent's process.
STRIP_ENV = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GEMINI_API_KEY")


@dataclass(frozen=True)
class Usage:
    input: int = 0
    output: int = 0
    thinking: int = 0
    cache_read: int = 0

    @property
    def total(self) -> int:
        return self.input + self.output + self.thinking

    def __add__(self, o: "Usage") -> "Usage":
        return Usage(self.input + o.input, self.output + o.output,
                     self.thinking + o.thinking, self.cache_read + o.cache_read)


@dataclass(frozen=True)
class AgyResult:
    status: str
    response: str = ""
    conversation_id: str = ""
    usage: Usage = Usage()
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "SUCCESS"


def permission_settings(worktree: str, protected: tuple[str, ...],
                        allow_commands: tuple[str, ...]) -> dict:
    """Per-run settings passed with --settings (never written to disk).

    Edits inside the worktree are allowed by --mode accept-edits; writes
    outside it default to Ask, which headless mode denies. Commands not in
    the allow list also default to Ask and are denied. No "ask" rules here,
    because Ask outranks Allow.
    """
    wt = worktree.rstrip("/")
    deny = [f"write_file({wt}/{p.rstrip('/')})" for p in protected]
    deny += ["read_url(*)", "execute_url(*)", "command(git push)", "command(git remote)",
             "command(gh)", "command(sudo)", "command(curl)", "command(wget)",
             "command(ssh)", "command(scp)", "command(security)"]
    return {"permissions": {"allow": [f"command({c})" for c in allow_commands],
                            "deny": deny}}


def build_argv(agy_bin: str, prompt: str, settings: dict, timeout_s: int,
               conversation_id: str | None = None, model: str | None = None,
               sandbox: bool = True) -> list[str]:
    argv = [agy_bin, "-p", prompt, "--output-format", "json",
            "--print-timeout", f"{int(timeout_s)}s", "--mode", "accept-edits",
            "--settings", json.dumps(settings)]
    if sandbox:
        argv.append("--sandbox")
    if conversation_id:
        argv += ["--conversation", conversation_id]
    if model:
        argv += ["--model", model]
    return argv


def parse_result(stdout: str, returncode: int) -> AgyResult:
    try:
        data = json.loads(stdout.strip().splitlines()[-1]) if stdout.strip() else None
    except (ValueError, IndexError):
        data = None
    if not isinstance(data, dict):
        return AgyResult(status="INVALID_OUTPUT", error=f"exit {returncode}: {stdout[-500:]}")
    u = data.get("usage") or {}
    usage = Usage(int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0),
                  int(u.get("thinking_tokens") or 0), int(u.get("cache_read_tokens") or 0))
    return AgyResult(status=str(data.get("status") or "UNKNOWN"),
                     response=str(data.get("response") or ""),
                     conversation_id=str(data.get("conversation_id") or ""),
                     usage=usage, error=str(data.get("error") or ""))


def subprocess_runner(argv, cwd, timeout, env):
    p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                       env=env, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout


def run_agy(argv, cwd: str, timeout_s: int, runner=subprocess_runner,
            base_env: dict | None = None) -> AgyResult:
    env = {k: v for k, v in (os.environ if base_env is None else base_env).items()
           if k not in STRIP_ENV}
    try:
        code, out = runner(argv, cwd, timeout_s + 60, env)
    except subprocess.TimeoutExpired:
        return AgyResult(status="TIMEOUT", error=f"agy ran past {timeout_s}s")
    return parse_result(out, code)
