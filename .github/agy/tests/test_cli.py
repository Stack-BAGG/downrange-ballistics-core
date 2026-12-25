import json

from agy_dispatch import cli


def write_event(tmp_path, body="/agy do x", login="bakerb15"):
    ev = {"action": "created",
          "issue": {"number": 5, "title": "T", "body": "B", "user": {"login": "bakerb15"}},
          "comment": {"id": 3, "body": body, "user": {"login": login, "type": "User"}}}
    p = tmp_path / "event.json"
    p.write_text(json.dumps(ev))
    return p


def write_cfg(tmp_path):
    p = tmp_path / "agy.toml"
    p.write_text('allowed_users = ["bakerb15"]\n')
    return p


def test_gate_writes_outputs_for_allowed(tmp_path):
    out = tmp_path / "out.txt"
    state = tmp_path / "state.json"
    rc = cli.main(["gate", "--event", str(write_event(tmp_path)),
                   "--config", str(write_cfg(tmp_path)),
                   "--github-output", str(out), "--state", str(state)])
    assert rc == 0
    text = out.read_text()
    assert "run=true" in text and "issue=5" in text and "branch=agy/issue-5" in text
    assert json.loads(state.read_text())["instruction"] == "do x"


def test_gate_refuses_stranger_quietly(tmp_path):
    out = tmp_path / "out.txt"
    rc = cli.main(["gate", "--event", str(write_event(tmp_path, login="mallory")),
                   "--config", str(write_cfg(tmp_path)),
                   "--github-output", str(out), "--state", str(tmp_path / "s.json")])
    assert rc == 0
    assert "run=false" in out.read_text()


def test_gate_output_has_no_free_text(tmp_path):
    # Free text from comments must not flow into GITHUB_OUTPUT (expression injection).
    out = tmp_path / "out.txt"
    cli.main(["gate", "--event", str(write_event(tmp_path, body="/agy $(curl evil)\nrun=false")),
              "--config", str(write_cfg(tmp_path)),
              "--github-output", str(out), "--state", str(tmp_path / "s.json")])
    assert "curl" not in out.read_text()
    assert out.read_text().count("run=") == 1
