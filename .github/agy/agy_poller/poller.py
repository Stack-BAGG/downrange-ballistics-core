"""One polling pass: find new /agy comments, run each job, report back."""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .agy_cli import Usage, build_argv, permission_settings, run_agy
from .agy_cli import subprocess_runner as agy_subprocess_runner
from .config import PollerConfig, RepoConfig, parse_repo_config
from .gitops import Git, branch_name, ensure_clone, prepare_worktree, remove_worktree
from .guards import forbidden_changes
from .prompt import build_retry_prompt, build_task_prompt
from .report import RunSummary, defang, render_comment
from .trigger import BOT_MARKER, Decision, evaluate, extract_instruction
from .verify import run_verify

REPO_CONFIG_PATH = ".github/agy/agy.toml"
OVERLAP = timedelta(minutes=2)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(iso: str) -> datetime:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def default_clone_url(repo: str) -> str:
    return f"https://github.com/{repo}.git"


def default_verify(commands, cwd, timeout):
    return run_verify(commands, cwd=cwd, timeout=timeout)


@dataclass
class LoopOutcome:
    text: str = ""
    attempts: int = 0
    verified: bool | None = None
    status: str = "NOT_RUN"
    usage: Usage = field(default_factory=Usage)


class Poller:
    def __init__(self, cfg: PollerConfig, *, state, gh_factory, clone_url=default_clone_url,
                 agy_runner=agy_subprocess_runner, verify=default_verify, now=utc_now,
                 clock=time.monotonic, dry_run=False, log=print):
        self.cfg = cfg
        self.state = state
        self.gh_factory = gh_factory
        self.clone_url = clone_url
        self.agy_runner = agy_runner
        self.verify = verify
        self.now = now
        self.clock = clock
        self.dry_run = dry_run
        self.log = log

    # ---- polling -------------------------------------------------------

    def poll_once(self) -> None:
        for repo in self.cfg.repos:
            try:
                self._poll_repo(repo)
            except Exception as e:  # keep going with the other repos
                self.log(f"{repo}: poll failed: {type(e).__name__}: {e}")
        if not self.dry_run:
            self.state.save()

    def _poll_repo(self, repo: str) -> None:
        gh = self.gh_factory(repo)
        now = self.now()
        since = self.state.last_poll(repo)
        if since is None:
            self.log(f"{repo}: first poll, only comments from now on will run")
            if not self.dry_run:
                self.state.set_last_poll(repo, now)
            return
        floor = _parse(since) - OVERLAP
        for c in gh.list_issue_comments(_fmt(floor)):
            self._consider(repo, gh, c, floor)
        if not self.dry_run:
            self.state.set_last_poll(repo, now)

    def _consider(self, repo, gh, c, floor) -> None:
        cid = int(c["id"])
        if self.state.seen(repo, cid):
            return
        body = c.get("body") or ""
        created = c.get("created_at")
        old = created is not None and _parse(created) < floor
        if old or BOT_MARKER in body or extract_instruction(body, self.cfg.trigger) is None:
            if not self.dry_run:
                self.state.mark(repo, cid, "skipped")
            return
        number = int(c["issue_url"].rstrip("/").split("/")[-1])
        issue = gh.get_issue(number)
        d = evaluate(c, issue, self.cfg.allowed_users, self.cfg.trigger)
        if not d.run:
            self.log(f"{repo}#{number}: skipped comment {cid}: {d.reason}")
            if not self.dry_run:
                self.state.mark(repo, cid, f"skipped: {d.reason}")
            return
        if self.dry_run:
            self.log(f"{repo}#{number}: would run comment {cid}: {d.instruction[:80]!r}")
            return
        self.state.mark(repo, cid, "started")
        self.state.save()
        outcome = self.run_job(repo, gh, d, issue)
        self.log(f"{repo}#{number}: {outcome}")
        self.state.mark(repo, cid, outcome)
        self.state.save()

    # ---- one job -------------------------------------------------------

    def run_job(self, repo: str, gh, d: Decision, issue: dict) -> str:
        n = d.issue_number
        deadline = self.clock() + self.cfg.job_timeout_minutes * 60
        name = repo.split("/")[1]
        clone_dir = self.cfg.work_dir / "repos" / name
        wt = self.cfg.work_dir / "worktrees" / f"{name}-issue-{n}"
        url = self.clone_url(repo)
        try:
            gh.react(d.comment_id, "eyes")
            base = gh.default_branch()
            ensure_clone(url, clone_dir)
            text = Git(clone_dir).show_file(f"origin/{base}", REPO_CONFIG_PATH)
            if text is None:
                gh.comment(n, f"{BOT_MARKER}\nThis repo is not set up for the Antigravity "
                              f"poller: `{REPO_CONFIG_PATH}` is missing on `{base}`.")
                return "not_set_up"
            rcfg = parse_repo_config(text)
            branch = branch_name(rcfg.branch_prefix, n)
            gh.comment(n, defang(f"{BOT_MARKER}\nAntigravity picked this up on `{branch}`.",
                                 self.cfg.trigger))
            prepare_worktree(url, clone_dir, wt, branch, base)
            prompt = build_task_prompt(
                repo=repo, issue_number=n, title=issue.get("title", ""),
                body=issue.get("body") or "", instruction=d.instruction,
                include_issue_text=d.include_issue_text, guidance=_guidance(wt),
                file_list=_tracked_files(wt), verify=list(rcfg.verify))
            loop = self.agent_loop(wt, rcfg, prompt, deadline)
            return self.publish(gh, wt, rcfg, n, issue, branch, base, loop)
        except Exception as e:
            self.log(f"{repo}#{n}: job failed: {type(e).__name__}: {e}")
            try:
                gh.comment(n, f"{BOT_MARKER}\nThe Antigravity run failed "
                              f"({type(e).__name__}). Details are in the poller log on "
                              "the laptop.")
            except Exception:
                pass
            return "failed"
        finally:
            remove_worktree(clone_dir, wt)

    def agent_loop(self, wt: Path, rcfg: RepoConfig, prompt: str, deadline: float) -> LoopOutcome:
        out = LoopOutcome()
        settings = permission_settings(str(wt), rcfg.protected_paths, rcfg.agent_allow_commands)
        conversation = None
        while out.attempts < rcfg.max_attempts:
            remaining = int(deadline - self.clock())
            if remaining < 60:
                out.status = "TIMEOUT"
                break
            out.attempts += 1
            argv = build_argv(self.cfg.agy_bin, prompt, settings, timeout_s=remaining,
                              conversation_id=conversation, model=self.cfg.model or None,
                              sandbox=self.cfg.sandbox)
            res = run_agy(argv, cwd=str(wt), timeout_s=remaining, runner=self.agy_runner)
            out.usage = out.usage + res.usage
            out.status = res.status
            out.text = res.response or res.error
            conversation = res.conversation_id or conversation
            if not res.ok:
                out.verified = False if rcfg.verify else None
                break
            checks = self.verify(list(rcfg.verify), str(wt),
                                 min(rcfg.command_timeout_seconds,
                                     max(int(deadline - self.clock()), 1)))
            if not checks:
                out.verified = None
                break
            if all(r.ok for r in checks):
                out.verified = True
                break
            out.verified = False
            failures = [(r.command, r.returncode, r.output) for r in checks if not r.ok]
            prompt = build_retry_prompt(attempt=out.attempts + 1,
                                        max_attempts=rcfg.max_attempts, failures=failures)
        return out

    def publish(self, gh, wt, rcfg, n, issue, branch, base, loop: LoopOutcome) -> str:
        git = Git(wt)
        summary = RunSummary(outcome="no_changes", pr_url=None, branch=branch,
                             attempts=loop.attempts, verified=loop.verified,
                             status=loop.status, usage=loop.usage, agent_text=loop.text)
        changed = git.changed_files()
        bad = forbidden_changes(changed, rcfg.protected_paths)
        if bad:
            summary.outcome, summary.problems = "blocked", bad
        elif changed:
            git.commit(f"agy: work on #{n}\n\nRequested in issue #{n}.")
            git.push(branch)
            pr = gh.find_open_pr(branch)
            if pr:
                summary.outcome = "pr_updated"
            else:
                body = defang(f"Closes #{n}\n\n{loop.text[:6000]}\n\n---\n"
                              "Opened by the Antigravity poller.", self.cfg.trigger)
                pr = gh.create_pr(branch, base, f"agy: {issue.get('title', '')[:200]}", body)
                summary.outcome = "pr_opened"
            summary.pr_url = pr["html_url"]
        gh.comment(n, render_comment(summary, trigger=self.cfg.trigger))
        return summary.outcome


def _guidance(wt: Path) -> str:
    parts = []
    for name in ("AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md"):
        p = Path(wt) / name
        if p.is_file():
            parts.append(f"## {name}\n{p.read_text()[:8000]}")
    return "\n\n".join(parts)


def _tracked_files(wt: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=wt, capture_output=True, text=True)
    return out.stdout.splitlines()
