import pytest

from agy_poller.config import ConfigError, PollerConfig, RepoConfig, load_poller_config, load_repo_config


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text)
    return p


def test_poller_defaults(tmp_path):
    cfg = load_poller_config(write(tmp_path, "c.toml",
                                   'repos = ["Stack-BAGG/core"]\nallowed_users = ["BakerB15"]\n'))
    assert isinstance(cfg, PollerConfig)
    assert cfg.repos == ("Stack-BAGG/core",)
    assert cfg.allowed_users == ("bakerb15",)
    assert cfg.trigger == "/agy"
    assert cfg.agy_bin == "agy" and cfg.gh_bin == "gh"
    assert cfg.job_timeout_minutes == 45
    assert str(cfg.work_dir).endswith("agy-poller")
    assert not str(cfg.work_dir).startswith("~")


def test_poller_needs_repos_and_users(tmp_path):
    with pytest.raises(ConfigError):
        load_poller_config(write(tmp_path, "c.toml", 'allowed_users = ["a"]\n'))
    with pytest.raises(ConfigError):
        load_poller_config(write(tmp_path, "c.toml", 'repos = ["o/r"]\n'))


def test_repo_names_must_be_owner_slash_name(tmp_path):
    with pytest.raises(ConfigError):
        load_poller_config(write(tmp_path, "c.toml", 'repos = ["core"]\nallowed_users = ["a"]\n'))


def test_trigger_must_not_be_an_at_mention(tmp_path):
    with pytest.raises(ConfigError):
        load_poller_config(write(tmp_path, "c.toml",
                                 'repos = ["o/r"]\nallowed_users = ["a"]\ntrigger = "@agy"\n'))


def test_repo_config_defaults(tmp_path):
    cfg = load_repo_config(write(tmp_path, "agy.toml", ""))
    assert isinstance(cfg, RepoConfig)
    assert cfg.verify == ()
    assert cfg.max_attempts == 3
    assert cfg.protected_paths == (".github/", ".git/")
    assert cfg.branch_prefix == "agy/issue-"
    assert cfg.agent_allow_commands == ()


def test_repo_config_full(tmp_path):
    cfg = load_repo_config(write(tmp_path, "agy.toml", """
verify = ["ctest"]
max_attempts = 2
protected_paths = [".github/", "LICENSE"]
agent_allow_commands = ["cmake", "ctest"]
"""))
    assert cfg.verify == ("ctest",)
    assert cfg.max_attempts == 2
    assert cfg.protected_paths == (".github/", "LICENSE")
    assert cfg.agent_allow_commands == ("cmake", "ctest")


def test_repo_config_bad_attempts(tmp_path):
    with pytest.raises(ConfigError):
        load_repo_config(write(tmp_path, "agy.toml", "max_attempts = 0\n"))
