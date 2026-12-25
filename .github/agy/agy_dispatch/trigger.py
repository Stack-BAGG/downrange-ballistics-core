"""Decide whether an issue_comment event should start a run."""
from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_INSTRUCTION = "Work on this issue as described."


@dataclass(frozen=True)
class Decision:
    run: bool
    reason: str
    issue_number: int | None = None
    comment_id: int | None = None
    instruction: str = ""
    include_issue_text: bool = False


def extract_instruction(body: str, trigger: str) -> str | None:
    """Return the text after the trigger, or None when the trigger is absent.

    The trigger must start a line and stand alone as a token.
    """
    pattern = re.compile(rf"(?m)^[ \t]*{re.escape(trigger)}(?![\w/-])[ \t]*(.*)", re.S)
    m = pattern.search(body or "")
    if not m:
        return None
    return m.group(1).strip()


def evaluate(event: dict, allowed_users: tuple[str, ...], trigger: str,
             allowed_bots: tuple[str, ...] = ()) -> Decision:
    if event.get("action") != "created":
        return Decision(False, "not a new comment")
    issue = event.get("issue") or {}
    comment = event.get("comment") or {}
    if issue.get("pull_request"):
        return Decision(False, "comment is on a pull request")
    user = comment.get("user") or {}
    login = (user.get("login") or "").lower()
    if user.get("type") == "Bot" and login not in {b.lower() for b in allowed_bots}:
        return Decision(False, "bot comment")
    instruction = extract_instruction(comment.get("body", ""), trigger)
    if instruction is None:
        return Decision(False, "no trigger")
    allowed = {u.lower() for u in allowed_users}
    if user.get("type") != "Bot" and login not in allowed:
        return Decision(False, "commenter not on allowlist")
    issue_author = ((issue.get("user") or {}).get("login") or "").lower()
    return Decision(
        run=True,
        reason="ok",
        issue_number=int(issue["number"]),
        comment_id=int(comment["id"]),
        instruction=instruction or DEFAULT_INSTRUCTION,
        include_issue_text=issue_author in allowed,
    )
