from agy_poller.trigger import BOT_MARKER, Decision, evaluate, extract_instruction

ALLOWED = ("bakerb15",)


def comment(body="/agy fix the drag table", login="bakerb15", user_type="User", cid=99):
    return {"id": cid, "body": body, "user": {"login": login, "type": user_type}}


def issue(author="bakerb15", is_pr=False, number=7):
    i = {"number": number, "title": "Drag table", "body": "Details", "user": {"login": author}}
    if is_pr:
        i["pull_request"] = {"url": "x"}
    return i


def test_extract_instruction_after_trigger():
    assert extract_instruction("/agy please add tests", "/agy") == "please add tests"


def test_extract_instruction_multiline_keeps_following_lines():
    assert extract_instruction("Thanks!\n/agy add a test\nfor drag", "/agy") == "add a test\nfor drag"


def test_extract_instruction_requires_token_boundary():
    assert extract_instruction("/agyfoo do it", "/agy") is None
    assert extract_instruction("see a/agy b", "/agy") is None


def test_extract_instruction_bare_trigger_is_empty_string():
    assert extract_instruction("/agy", "/agy") == ""


def test_allowed_user_runs():
    assert evaluate(comment(), issue(), ALLOWED, "/agy") == Decision(
        run=True, reason="ok", issue_number=7, comment_id=99,
        instruction="fix the drag table", include_issue_text=True)


def test_login_match_is_case_insensitive():
    assert evaluate(comment(login="BakerB15"), issue(), ALLOWED, "/agy").run


def test_stranger_is_refused():
    d = evaluate(comment(login="mallory"), issue(), ALLOWED, "/agy")
    assert not d.run and d.reason == "commenter not on allowlist"


def test_bots_are_refused():
    d = evaluate(comment(user_type="Bot"), issue(), ALLOWED, "/agy")
    assert not d.run and d.reason == "bot comment"


def test_pull_request_comments_are_ignored():
    d = evaluate(comment(), issue(is_pr=True), ALLOWED, "/agy")
    assert not d.run and d.reason == "comment is on a pull request"


def test_poller_own_comments_are_ignored():
    # The poller comments as the same account, so it marks its own comments.
    d = evaluate(comment(body=f"{BOT_MARKER}\n/agy again"), issue(), ALLOWED, "/agy")
    assert not d.run and d.reason == "poller comment"


def test_no_trigger_no_run():
    d = evaluate(comment(body="nice work"), issue(), ALLOWED, "/agy")
    assert not d.run and d.reason == "no trigger"


def test_issue_text_dropped_when_issue_author_not_allowed():
    d = evaluate(comment(), issue(author="stranger"), ALLOWED, "/agy")
    assert d.run and d.include_issue_text is False


def test_empty_instruction_gets_default():
    d = evaluate(comment(body="/agy"), issue(), ALLOWED, "/agy")
    assert d.run and d.instruction == "Work on this issue as described."
