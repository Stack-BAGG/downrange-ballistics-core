from agy_poller import cli
from agy_poller.lock import single_instance


def test_run_skips_when_another_poll_holds_the_lock(tmp_path, capsys, monkeypatch):
    cfg = tmp_path / "c.toml"
    cfg.write_text(f'repos = ["o/r"]\nallowed_users = ["a"]\nwork_dir = "{tmp_path}"\n')
    monkeypatch.setattr(cli, "gh_token", lambda gh: (_ for _ in ()).throw(AssertionError))
    with single_instance(tmp_path / "poller.lock"):
        assert cli.main(["run", "--config", str(cfg)]) == 0
    assert "still running" in capsys.readouterr().out


def test_check_reports_missing_tools(tmp_path, capsys):
    cfg = tmp_path / "c.toml"
    cfg.write_text('repos = ["o/r"]\nallowed_users = ["a"]\n'
                   'agy_bin = "/nonexistent/agy"\ngh_bin = "/nonexistent/gh"\n')
    assert cli.main(["check", "--config", str(cfg)]) == 1
    out = capsys.readouterr().out
    assert "Antigravity sign-in: NOT OK" in out and "o/r" in out
