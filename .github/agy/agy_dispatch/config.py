"""Load and validate .github/agy/agy.toml."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    allowed_users: tuple[str, ...]
    allowed_bots: tuple[str, ...] = ()
    trigger: str = "/agy"
    model: str = "gemini-4-hydrogen"
    max_attempts: int = 3
    verify: tuple[str, ...] = ()
    protected_paths: tuple[str, ...] = (".github/", ".git/")
    branch_prefix: str = "agy/issue-"
    command_timeout_seconds: int = 1200
    max_model_calls: int = 80
    max_total_tokens: int = 3_000_000
    input_per_mtok: float = 1.50
    cached_input_per_mtok: float = 0.075
    output_per_mtok: float = 7.50


def load_config(path: str | Path) -> Config:
    raw = tomllib.loads(Path(path).read_text())
    users = tuple(u.strip().lower() for u in raw.get("allowed_users", []) if u.strip())
    if not users:
        raise ConfigError("allowed_users must list at least one GitHub login")

    trigger = raw.get("trigger", Config.trigger)
    if not trigger or trigger.startswith("@") or any(c.isspace() for c in trigger):
        raise ConfigError("trigger must be one word and must not start with @")

    attempts = int(raw.get("max_attempts", Config.max_attempts))
    if attempts < 1:
        raise ConfigError("max_attempts must be at least 1")

    budget = raw.get("budget", {})
    pricing = raw.get("pricing", {})
    return Config(
        allowed_users=users,
        allowed_bots=tuple(b.strip().lower() for b in raw.get("allowed_bots", []) if b.strip()),
        trigger=trigger,
        model=raw.get("model", Config.model),
        max_attempts=attempts,
        verify=tuple(raw.get("verify", ())),
        protected_paths=tuple(raw.get("protected_paths", Config.protected_paths)),
        branch_prefix=raw.get("branch_prefix", Config.branch_prefix),
        command_timeout_seconds=int(raw.get("command_timeout_seconds",
                                            Config.command_timeout_seconds)),
        max_model_calls=int(budget.get("max_model_calls", Config.max_model_calls)),
        max_total_tokens=int(budget.get("max_total_tokens", Config.max_total_tokens)),
        input_per_mtok=float(pricing.get("input_per_mtok", Config.input_per_mtok)),
        cached_input_per_mtok=float(pricing.get("cached_input_per_mtok",
                                                Config.cached_input_per_mtok)),
        output_per_mtok=float(pricing.get("output_per_mtok", Config.output_per_mtok)),
    )
