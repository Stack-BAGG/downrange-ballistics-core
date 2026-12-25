"""Command-line steps called by .github/workflows/agy.yml.

gate    decide from the event whether to run (no secrets needed)
ack     react and comment that the run started
branch  check out agy/issue-N, reusing it if it exists
agent   run the agent and the checks (needs GEMINI_API_KEY only)
publish guard the diff, commit, push, open or reuse the PR, comment back
fail    comment that the run failed
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from .config import load_config
from .cost import Pricing, Usage, estimate_cost
from .github_api import GitHub
from .gitops import Git, branch_name
from .guards import forbidden_changes
from .prompt import build_task_prompt
from .report import RunSummary, render_comment
from .trigger import evaluate

# Names scrubbed from the environment before the agent harness starts.
SECRET_ENV = ("GEMINI_API_KEY", "GH_TOKEN", "GITHUB_TOKEN", "ACTIONS_RUNTIME_TOKEN",
              "ACTIONS_ID_TOKEN_REQUEST_TOKEN", "ACTIONS_ID_TOKEN_REQUEST_URL")


def _read_json(path):
    return json.loads(Path(path).read_text())


def _write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2))


def cmd_gate(a) -> int:
    cfg = load_config(a.config)
    event = _read_json(a.event)
    d = evaluate(event, cfg.allowed_users, cfg.trigger, cfg.allowed_bots)
    print(f"gate: run={d.run} reason={d.reason}")
    lines = [f"run={'true' if d.run else 'false'}"]
    if d.run:
        lines += [f"issue={d.issue_number}", f"branch={branch_name(cfg.branch_prefix, d.issue_number)}"]
        issue = event["issue"]
        _write_json(a.state, {
            "issue_number": d.issue_number, "comment_id": d.comment_id,
            "instruction": d.instruction, "include_issue_text": d.include_issue_text,
            "title": issue.get("title", ""), "body": issue.get("body") or "",
            "branch": branch_name(cfg.branch_prefix, d.issue_number),
        })
    # Only fixed keys and integers go to GITHUB_OUTPUT; never comment text.
    with open(a.github_output, "a") as f:
        f.write("\n".join(lines) + "\n")
    return 0


def _gh(repo):
    return GitHub(repo, os.environ["GH_TOKEN"])


def cmd_ack(a) -> int:
    st = _read_json(a.state)
    gh = _gh(a.repo)
    gh.react(st["comment_id"], "eyes")
    gh.comment(st["issue_number"], f"Antigravity picked this up on `{st['branch']}`. "
               f"Run log: {a.run_url}")
    return 0


def cmd_branch(a) -> int:
    st = _read_json(a.state)
    Git(a.workspace).checkout_issue_branch(st["branch"], base=a.base)
    return 0


def _guidance(workspace: Path) -> str:
    parts = []
    for name in ("AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md"):
        p = workspace / name
        if p.is_file():
            parts.append(f"## {name}\n{p.read_text()[:8000]}")
    return "\n\n".join(parts)


def _tracked_files(workspace: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=workspace, capture_output=True, text=True)
    return out.stdout.splitlines()


def cmd_agent(a) -> int:
    from .agent_runner import build_agent, run_agent_loop
    from .verify import run_verify

    cfg = load_config(a.config)
    st = _read_json(a.state)
    ws = Path(a.workspace).resolve()
    api_key = os.environ.get("GEMINI_API_KEY", "")
    for name in SECRET_ENV:
        os.environ.pop(name, None)
    if not api_key:
        print("GEMINI_API_KEY is not set", file=sys.stderr)
        return 2

    prompt = build_task_prompt(
        repo=a.repo, issue_number=st["issue_number"], title=st["title"], body=st["body"],
        instruction=st["instruction"], include_issue_text=st["include_issue_text"],
        guidance=_guidance(ws), file_list=_tracked_files(ws), verify=list(cfg.verify))
    agent = build_agent(workspace=str(ws), api_key=api_key, model=cfg.model,
                        protected=cfg.protected_paths, max_model_calls=cfg.max_model_calls,
                        max_total_tokens=cfg.max_total_tokens)
    verify = lambda: run_verify(cfg.verify, cwd=str(ws), run_as=a.run_as or None,
                                timeout=cfg.command_timeout_seconds,
                                sync_dir=a.sync_dir or None)
    outcome = asyncio.run(run_agent_loop(agent=agent, first_prompt=prompt,
                                         max_attempts=cfg.max_attempts, verify=verify))
    _write_json(a.result, {
        "text": outcome.text, "attempts": outcome.attempts, "verified": outcome.verified,
        "stop_reason": outcome.stop_reason, "usage": outcome.usage.__dict__,
        "checks": [{"command": r.command, "ok": r.ok} for r in outcome.last_checks],
    })
    print(f"agent: attempts={outcome.attempts} verified={outcome.verified} "
          f"stop={outcome.stop_reason} tokens={outcome.usage.total}")
    return 0


def cmd_publish(a) -> int:
    cfg = load_config(a.config)
    st = _read_json(a.state)
    res = _read_json(a.result)
    gh = _gh(a.repo)
    git = Git(a.workspace)
    usage = Usage(**res["usage"])
    cost = estimate_cost(usage, Pricing(cfg.input_per_mtok, cfg.cached_input_per_mtok,
                                        cfg.output_per_mtok))
    summary = RunSummary(outcome="no_changes", pr_url=None, branch=st["branch"],
                         attempts=res["attempts"], verified=res["verified"],
                         stop_reason=res["stop_reason"], usage=usage, cost_usd=cost,
                         agent_text=res["text"], run_url=a.run_url)
    changed = git.changed_files()
    bad = forbidden_changes(changed, cfg.protected_paths)
    if bad:
        summary.outcome, summary.problems = "blocked", bad
    elif changed:
        n = st["issue_number"]
        git.commit(f"agy: work on #{n}\n\nRequested in issue #{n}. See the PR for details.",
                   author=gh.bot_identity(a.app_slug))
        git.push(st["branch"], token=os.environ["GH_TOKEN"])
        pr = gh.find_open_pr(st["branch"])
        if pr:
            summary.outcome = "pr_updated"
        else:
            body = (f"Closes #{n}\n\n{res['text'][:6000]}\n\n---\n"
                    f"Opened by the Antigravity workflow. Run log: {a.run_url}")
            pr = gh.create_pr(st["branch"], a.base, f"agy: {st['title'][:200]}", body)
            summary.outcome = "pr_opened"
        summary.pr_url = pr["html_url"]
    gh.comment(st["issue_number"], render_comment(summary, trigger=cfg.trigger))
    return 0


def cmd_fail(a) -> int:
    st = _read_json(a.state)
    _gh(a.repo).comment(st["issue_number"],
                        f"The Antigravity run failed before it finished. Run log: {a.run_url}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="agy_dispatch")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gate")
    g.add_argument("--event", required=True)
    g.add_argument("--config", required=True)
    g.add_argument("--github-output", required=True)
    g.add_argument("--state", required=True)
    g.set_defaults(fn=cmd_gate)

    for name, fn in (("ack", cmd_ack), ("fail", cmd_fail)):
        s = sub.add_parser(name)
        s.add_argument("--state", required=True)
        s.add_argument("--repo", required=True)
        s.add_argument("--run-url", required=True)
        s.set_defaults(fn=fn)

    b = sub.add_parser("branch")
    b.add_argument("--state", required=True)
    b.add_argument("--workspace", required=True)
    b.add_argument("--base", required=True)
    b.set_defaults(fn=cmd_branch)

    ag = sub.add_parser("agent")
    for opt in ("--state", "--config", "--workspace", "--result", "--repo"):
        ag.add_argument(opt, required=True)
    ag.add_argument("--run-as", default="")
    ag.add_argument("--sync-dir", default="")
    ag.set_defaults(fn=cmd_agent)

    pb = sub.add_parser("publish")
    for opt in ("--state", "--config", "--result", "--workspace", "--repo", "--base",
                "--run-url", "--app-slug"):
        pb.add_argument(opt, required=True)
    pb.set_defaults(fn=cmd_publish)

    a = p.parse_args(argv)
    return a.fn(a)
