"""The comment posted back on the issue."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .cost import Usage

MAX_AGENT_TEXT = 4000


@dataclass
class RunSummary:
    outcome: str  # pr_opened | pr_updated | no_changes | blocked | failed
    pr_url: str | None
    branch: str
    attempts: int
    verified: bool | None
    stop_reason: str
    usage: Usage
    cost_usd: float
    agent_text: str
    run_url: str
    problems: list[str] = field(default_factory=list)


def _defang(text: str, trigger: str | None) -> str:
    """Break the trigger wherever it would start a line, so we never re-trigger."""
    if not trigger:
        return text
    pattern = re.compile(rf"(?m)^([ \t]*){re.escape(trigger)}")
    return pattern.sub(lambda m: m.group(1) + trigger[0] + "\u200b" + trigger[1:], text)


def render_comment(s: RunSummary, trigger: str | None = "/agy") -> str:
    head = {
        "pr_opened": f"Opened {s.pr_url} from `{s.branch}`.",
        "pr_updated": f"Pushed new commits to {s.pr_url}.",
        "no_changes": "The agent finished with no file changes.",
        "blocked": "The agent changed protected paths, so nothing was pushed.",
        "failed": "The run failed before it could finish.",
    }.get(s.outcome, s.outcome)
    lines = [head, ""]
    if s.verified is True:
        lines.append(f"Checks passed after {s.attempts} attempt(s).")
    elif s.verified is False:
        lines.append(f"Checks did not pass after {s.attempts} attempt(s). Review before merging.")
    if s.stop_reason not in ("", "UNSPECIFIED"):
        lines.append(f"The agent stopped early: `{s.stop_reason}`.")
    if s.problems:
        lines.append("Protected paths touched:")
        lines.extend(f"- `{p}`" for p in s.problems)
    lines.append(f"Tokens: {s.usage.total:,} (cached input {s.usage.cached:,}). "
                 f"Estimated cost: ${s.cost_usd:.2f}.")
    lines.append(f"Run log: {s.run_url}")
    text = s.agent_text.strip()
    if text:
        if len(text) > MAX_AGENT_TEXT:
            text = text[:MAX_AGENT_TEXT] + "\n...[cut]"
        lines += ["", "<details><summary>Agent summary</summary>", "", text, "", "</details>"]
    return _defang("\n".join(lines), trigger)
