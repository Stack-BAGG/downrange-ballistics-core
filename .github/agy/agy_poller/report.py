"""The comment posted back on the issue."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .agy_cli import Usage
from .trigger import BOT_MARKER

MAX_AGENT_TEXT = 4000


@dataclass
class RunSummary:
    outcome: str  # pr_opened | pr_updated | no_changes | blocked | failed
    pr_url: str | None
    branch: str
    attempts: int
    verified: bool | None
    status: str
    usage: Usage
    agent_text: str
    problems: list[str] = field(default_factory=list)


def defang(text: str, trigger: str | None) -> str:
    """Break the trigger wherever it would start a line."""
    if not trigger:
        return text
    pattern = re.compile(rf"(?m)^([ \t]*){re.escape(trigger)}")
    return pattern.sub(lambda m: m.group(1) + trigger[0] + "\u200b" + trigger[1:], text)


def render_comment(s: RunSummary, trigger: str | None = "/agy") -> str:
    head = {
        "pr_opened": f"Opened {s.pr_url} from `{s.branch}`.",
        "pr_updated": f"Pushed new commits to {s.pr_url}.",
        "no_changes": "Antigravity finished with no file changes.",
        "blocked": "Antigravity changed protected paths, so nothing was pushed.",
        "failed": "The run failed before it could finish.",
    }.get(s.outcome, s.outcome)
    lines = [BOT_MARKER, head, ""]
    if s.status != "SUCCESS":
        lines.append(f"Antigravity ended with status `{s.status}`.")
    if s.verified is True:
        lines.append(f"Checks passed after {s.attempts} attempt(s).")
    elif s.verified is False:
        lines.append(f"Checks did not pass after {s.attempts} attempt(s). Review before merging.")
    if s.problems:
        lines.append("Protected paths touched:")
        lines.extend(f"- `{p}`" for p in s.problems)
    lines.append(f"Tokens: {s.usage.total:,}. Runs on the laptop's Antigravity sign-in.")
    text = s.agent_text.strip()
    if text:
        if len(text) > MAX_AGENT_TEXT:
            text = text[:MAX_AGENT_TEXT] + "\n...[cut]"
        lines += ["", "<details><summary>Agent summary</summary>", "", text, "", "</details>"]
    return defang("\n".join(lines), trigger)
