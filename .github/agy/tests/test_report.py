from agy_poller.agy_cli import Usage
from agy_poller.report import RunSummary, render_comment
from agy_poller.trigger import BOT_MARKER, extract_instruction


def summary(**kw):
    base = dict(outcome="pr_opened", pr_url="https://github.com/o/r/pull/9",
                branch="agy/issue-7", attempts=1, verified=True, status="SUCCESS",
                usage=Usage(1000, 200, 50, 0), agent_text="Added a test.", problems=[])
    base.update(kw)
    return RunSummary(**base)


def test_pr_comment_has_link_and_tokens():
    text = render_comment(summary())
    assert "https://github.com/o/r/pull/9" in text
    assert "1,250" in text
    assert "Added a test." in text


def test_comment_carries_marker():
    assert render_comment(summary()).startswith(BOT_MARKER)


def test_comment_cannot_retrigger():
    text = render_comment(summary(agent_text="/agy run again"), trigger="/agy")
    assert extract_instruction(text, "/agy") is None


def test_failed_verify_is_flagged():
    assert "did not pass" in render_comment(summary(verified=False, attempts=3)).lower()


def test_no_changes_outcome():
    assert "no file changes" in render_comment(summary(outcome="no_changes", pr_url=None)).lower()


def test_blocked_outcome_lists_problems():
    text = render_comment(summary(outcome="blocked", pr_url=None,
                                  problems=[".github/workflows/x.yml"]))
    assert ".github/workflows/x.yml" in text


def test_non_success_status_is_shown():
    assert "TIMEOUT" in render_comment(summary(status="TIMEOUT"))


def test_long_agent_text_is_truncated():
    assert len(render_comment(summary(agent_text="x" * 50_000))) < 10_000
