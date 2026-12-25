from agy_dispatch.cost import Usage
from agy_dispatch.report import RunSummary, render_comment

RUN_URL = "https://github.com/o/r/actions/runs/1"


def summary(**kw):
    base = dict(outcome="pr_opened", pr_url="https://github.com/o/r/pull/9",
                branch="agy/issue-7", attempts=1, verified=True,
                stop_reason="UNSPECIFIED", usage=Usage(1000, 0, 200, 0),
                cost_usd=0.0030, agent_text="Added a test.", run_url=RUN_URL,
                problems=[])
    base.update(kw)
    return RunSummary(**base)


def test_pr_comment_has_link_and_cost():
    text = render_comment(summary())
    assert "https://github.com/o/r/pull/9" in text
    assert "$0.00" in text  # rounded to cents
    assert RUN_URL in text
    assert "Added a test." in text


def test_comment_cannot_retrigger_the_bot():
    from agy_dispatch.trigger import extract_instruction
    text = render_comment(summary(agent_text="/agy run again"), trigger="/agy")
    assert extract_instruction(text, "/agy") is None


def test_failed_verify_is_flagged():
    text = render_comment(summary(verified=False, attempts=3))
    assert "did not pass" in text.lower()


def test_no_changes_outcome():
    text = render_comment(summary(outcome="no_changes", pr_url=None))
    assert "no file changes" in text.lower()


def test_blocked_outcome_lists_problems():
    text = render_comment(summary(outcome="blocked", pr_url=None,
                                  problems=[".github/workflows/agy.yml"]))
    assert ".github/workflows/agy.yml" in text


def test_long_agent_text_is_truncated():
    text = render_comment(summary(agent_text="x" * 50_000))
    assert len(text) < 10_000
