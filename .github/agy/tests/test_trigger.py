from agy_dispatch.trigger import Decision, evaluate, extract_instruction

ALLOWED = ("bakerb15",)


def event(body="/agy fix the drag table", login="bakerb15", user_type="User",
          issue_author="bakerb15", is_pr=False, action="created"):
    issue = {"number": 7, "title": "Drag table", "body": "Details here",
             "user": {"login": issue_author}}
    if is_pr:
        issue["pull_request"] = {"url": "x"}
    return {
        "action": action,
        "issue": issue,
        "comment": {"id": 99, "body": body,
                    "user": {"login": login, "type": user_type}},
    }


def test_extract_instruction_after_trigger():
    assert extract_instruction("/agy please add tests", "/agy") == "please add tests"


def test_extract_instruction_multiline_keeps_following_lines():
    text = "Thanks!\n/agy add a unit test\nfor the drag model"
    assert extract_instruction(text, "/agy") == "add a unit test\nfor the drag model"


def test_extract_instruction_requires_token_boundary():
    assert extract_instruction("/agyfoo do it", "/agy") is None
    assert extract_instruction("see a/agy b", "/agy") is None


def test_extract_instruction_bare_trigger_is_empty_string():
    assert extract_instruction("/agy", "/agy") == ""


def test_allowed_user_runs():
    d = evaluate(event(), ALLOWED, "/agy")
    assert d == Decision(run=True, reason="ok", issue_number=7, comment_id=99,
                         instruction="fix the drag table", include_issue_text=True)


def test_login_match_is_case_insensitive():
    assert evaluate(event(login="BakerB15"), ALLOWED, "/agy").run


def test_stranger_is_refused():
    d = evaluate(event(login="mallory"), ALLOWED, "/agy")
    assert not d.run and d.reason == "commenter not on allowlist"


def test_bots_are_refused_even_if_listed():
    d = evaluate(event(login="bakerb15", user_type="Bot"), ALLOWED, "/agy")
    assert not d.run and d.reason == "bot comment"


def test_pull_request_comments_are_ignored():
    d = evaluate(event(is_pr=True), ALLOWED, "/agy")
    assert not d.run and d.reason == "comment is on a pull request"


def test_edited_comments_are_ignored():
    assert not evaluate(event(action="edited"), ALLOWED, "/agy").run


def test_no_trigger_no_run():
    d = evaluate(event(body="nice work"), ALLOWED, "/agy")
    assert not d.run and d.reason == "no trigger"


def test_issue_text_dropped_when_issue_author_not_allowed():
    d = evaluate(event(issue_author="stranger"), ALLOWED, "/agy")
    assert d.run and d.include_issue_text is False


def test_empty_instruction_gets_default():
    d = evaluate(event(body="/agy"), ALLOWED, "/agy")
    assert d.run and d.instruction == "Work on this issue as described."


def test_listed_bot_can_trigger():
    d = evaluate(event(login="claude[bot]", user_type="Bot", issue_author="bakerb15"),
                 ALLOWED, "/agy", allowed_bots=("claude[bot]",))
    assert d.run


def test_unlisted_bot_still_refused_when_bots_configured():
    d = evaluate(event(login="agy-runner[bot]", user_type="Bot"), ALLOWED, "/agy",
                 allowed_bots=("claude[bot]",))
    assert not d.run and d.reason == "bot comment"


def test_listed_bot_does_not_unlock_issue_text():
    d = evaluate(event(login="claude[bot]", user_type="Bot", issue_author="claude[bot]"),
                 ALLOWED, "/agy", allowed_bots=("claude[bot]",))
    assert d.run and d.include_issue_text is False
