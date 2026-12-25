"""Entry point.

  python -m agy_poller run   --config ~/.config/agy-poller/config.toml [--dry-run]
  python -m agy_poller check --config ~/.config/agy-poller/config.toml
"""
from __future__ import annotations

import argparse
import subprocess
import sys

from .config import load_poller_config
from .github_api import GitHub
from .lock import AlreadyRunning, single_instance
from .poller import Poller
from .state import State


def gh_token(gh_bin: str) -> str:
    p = subprocess.run([gh_bin, "auth", "token"], capture_output=True, text=True)
    if p.returncode != 0 or not p.stdout.strip():
        raise SystemExit("gh is not signed in: run `gh auth login`")
    return p.stdout.strip()


def cmd_run(a) -> int:
    cfg = load_poller_config(a.config)
    try:
        with single_instance(cfg.work_dir / "poller.lock"):
            token = gh_token(cfg.gh_bin)
            state = State.load(cfg.work_dir / "state.json")
            Poller(cfg, state=state, gh_factory=lambda repo: GitHub(repo, token),
                   dry_run=a.dry_run).poll_once()
    except AlreadyRunning:
        print("another poll is still running; skipping this one")
    return 0


def cmd_check(a) -> int:
    cfg = load_poller_config(a.config)
    ok = True
    for label, argv in (("Antigravity sign-in", [cfg.agy_bin, "login", "--status"]),
                        ("GitHub CLI sign-in", [cfg.gh_bin, "auth", "status"])):
        try:
            code = subprocess.run(argv, capture_output=True).returncode
        except FileNotFoundError:
            code = 127
        print(f"{label}: {'ok' if code == 0 else 'NOT OK (exit %d)' % code}")
        ok &= code == 0
    if sys.version_info < (3, 11):
        print("Python: NOT OK (need 3.11+)")
        ok = False
    print(f"Watching: {', '.join(cfg.repos)}")
    print(f"Allowed: {', '.join(cfg.allowed_users)}  Trigger: {cfg.trigger}")
    print(f"Work dir: {cfg.work_dir}")
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="agy_poller")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--config", required=True)
    r.add_argument("--dry-run", action="store_true")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("check")
    c.add_argument("--config", required=True)
    c.set_defaults(fn=cmd_check)
    a = p.parse_args(argv)
    return a.fn(a)
