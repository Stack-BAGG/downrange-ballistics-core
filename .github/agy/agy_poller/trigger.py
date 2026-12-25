"""Decide whether an issue comment should start a job."""
from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_INSTRUCTION = "Work on this issue as described."
# The poller comments as the same GitHub account as the person, so it tags
# its own comments and skips anything carrying the tag.
BOT_MARKER = "<!-- agy-poller -->"


@dataclass(frozen=True)
class Decision:
    run: bool
    reason: str
    issue_number: int | None = None
    comment_id: int | None = None
    instruction: str = ""
    include_issue_text: bool = False


def extract_instruction(body: str, trigger: str) -> str | None:
    """Text after the trigger, or None. The trigger must start a line."""
    pattern = re.compile(rf"(?m)^[ \t]*{re.escape(trigger)}(?![\w/-])[ \t]*(.*)", re.S)
    m = pattern.search(body or "")
    return m.group(1).strip() if m else None


def evaluate(comment: dict, issue: dict, allowed_users: tuple[str, ...],
             trigger: str) -> Decision:
    if issue.get("pull_request"):
        return Decision(False, "comment is on a pull request")
    user = comment.get("user") or {}
    if user.get("type") == "Bot":
        return Decision(False, "bot comment")
    body = comment.get("body") or ""
    if BOT_MARKER in body:
        return Decision(False, "poller comment")
    instruction = extract_instruction(body, trigger)
    if instruction is None:
        return Decision(False, "no trigger")
    allowed = {u.lower() for u in allowed_users}
    if (user.get("login") or "").lower() not in allowed:
        return Decision(False, "commenter not on allowlist")
    issue_author = ((issue.get("user") or {}).get("login") or "").lower()
    return Decision(True, "ok", issue_number=int(issue["number"]),
                    comment_id=int(comment["id"]),
                    instruction=instruction or DEFAULT_INSTRUCTION,
                    include_issue_text=issue_author in allowed)
