"""Two config files.

- Poller config (on the laptop): which repos to watch, who may trigger, paths.
- Repo config (.github/agy/agy.toml, read from the repo's default branch):
  checks to run, protected paths, attempts.
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class PollerConfig:
    repos: tuple[str, ...]
    allowed_users: tuple[str, ...]
    work_dir: Path = Path("~/agy-poller").expanduser()
    trigger: str = "/agy"
    agy_bin: str = "agy"
    gh_bin: str = "gh"
    model: str = ""
    job_timeout_minutes: int = 45
    sandbox: bool = True


@dataclass(frozen=True)
class RepoConfig:
    verify: tuple[str, ...] = ()
    max_attempts: int = 3
    protected_paths: tuple[str, ...] = (".github/", ".git/")
    branch_prefix: str = "agy/issue-"
    agent_allow_commands: tuple[str, ...] = ()
    command_timeout_seconds: int = 1200


_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def load_poller_config(path: str | Path) -> PollerConfig:
    raw = tomllib.loads(Path(path).read_text())
    repos = tuple(raw.get("repos", ()))
    if not repos:
        raise ConfigError("repos must list at least one owner/name")
    for r in repos:
        if not _REPO.match(r):
            raise ConfigError(f"repo {r!r} must look like owner/name")
    users = tuple(u.strip().lower() for u in raw.get("allowed_users", ()) if u.strip())
    if not users:
        raise ConfigError("allowed_users must list at least one GitHub login")
    trigger = raw.get("trigger", PollerConfig.trigger)
    if not trigger or trigger.startswith("@") or any(c.isspace() for c in trigger):
        raise ConfigError("trigger must be one word and must not start with @")
    timeout = int(raw.get("job_timeout_minutes", PollerConfig.job_timeout_minutes))
    if timeout < 1:
        raise ConfigError("job_timeout_minutes must be at least 1")
    return PollerConfig(
        repos=repos,
        allowed_users=users,
        work_dir=Path(raw.get("work_dir", "~/agy-poller")).expanduser(),
        trigger=trigger,
        agy_bin=raw.get("agy_bin", PollerConfig.agy_bin),
        gh_bin=raw.get("gh_bin", PollerConfig.gh_bin),
        model=raw.get("model", ""),
        job_timeout_minutes=timeout,
        sandbox=bool(raw.get("sandbox", True)),
    )


def parse_repo_config(text: str) -> RepoConfig:
    raw = tomllib.loads(text)
    attempts = int(raw.get("max_attempts", RepoConfig.max_attempts))
    if attempts < 1:
        raise ConfigError("max_attempts must be at least 1")
    return RepoConfig(
        verify=tuple(raw.get("verify", ())),
        max_attempts=attempts,
        protected_paths=tuple(raw.get("protected_paths", RepoConfig.protected_paths)),
        branch_prefix=raw.get("branch_prefix", RepoConfig.branch_prefix),
        agent_allow_commands=tuple(raw.get("agent_allow_commands", ())),
        command_timeout_seconds=int(raw.get("command_timeout_seconds",
                                            RepoConfig.command_timeout_seconds)),
    )


def load_repo_config(path: str | Path) -> RepoConfig:
    return parse_repo_config(Path(path).read_text())
