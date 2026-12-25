import json

from agy_poller.state import State


def test_new_state_is_empty(tmp_path):
    s = State.load(tmp_path / "s.json")
    assert s.last_poll("o/r") is None
    assert not s.seen("o/r", 1)


def test_roundtrip(tmp_path):
    p = tmp_path / "s.json"
    s = State.load(p)
    s.set_last_poll("o/r", "2026-12-25T00:00:00Z")
    s.mark("o/r", 5, "pr_opened")
    s.save()
    s2 = State.load(p)
    assert s2.last_poll("o/r") == "2026-12-25T00:00:00Z"
    assert s2.seen("o/r", 5)
    assert json.loads(p.read_text())["repos"]["o/r"]["comments"]["5"] == "pr_opened"


def test_seen_ids_are_capped(tmp_path):
    s = State.load(tmp_path / "s.json")
    for i in range(700):
        s.mark("o/r", i, "skipped")
    s.save()
    s2 = State.load(tmp_path / "s.json")
    assert s2.seen("o/r", 699) and not s2.seen("o/r", 0)


def test_corrupt_state_is_set_aside(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{oops")
    s = State.load(p)
    assert s.last_poll("o/r") is None
    assert (tmp_path / "s.json.corrupt").exists()
