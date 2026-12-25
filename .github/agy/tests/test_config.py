import pytest

from agy_dispatch.config import Config, ConfigError, load_config


def write(tmp_path, text):
    p = tmp_path / "agy.toml"
    p.write_text(text)
    return p


def test_defaults_fill_missing_fields(tmp_path):
    cfg = load_config(write(tmp_path, 'allowed_users = ["bakerb15"]\n'))
    assert cfg.trigger == "/agy"
    assert cfg.allowed_users == ("bakerb15",)
    assert cfg.model == "gemini-4-hydrogen"
    assert cfg.max_attempts == 3
    assert cfg.verify == ()
    assert cfg.protected_paths == (".github/", ".git/")
    assert cfg.allowed_bots == ()


def test_allowed_bots(tmp_path):
    cfg = load_config(write(tmp_path, 'allowed_users = ["a"]\nallowed_bots = ["Claude[bot]"]\n'))
    assert cfg.allowed_bots == ("claude[bot]",)


def test_full_config(tmp_path):
    cfg = load_config(write(tmp_path, """
trigger = "/build"
allowed_users = ["BakerB15", "helper"]
model = "gemini-x"
max_attempts = 2
verify = ["make test"]
protected_paths = [".github/", "LICENSE"]
branch_prefix = "bot/issue-"

[budget]
max_model_calls = 10
max_total_tokens = 5000

[pricing]
input_per_mtok = 2.0
cached_input_per_mtok = 0.1
output_per_mtok = 9.0
"""))
    # logins are compared case-insensitively, so they are stored lowercased
    assert cfg.allowed_users == ("bakerb15", "helper")
    assert cfg.trigger == "/build"
    assert cfg.max_attempts == 2
    assert cfg.verify == ("make test",)
    assert cfg.protected_paths == (".github/", "LICENSE")
    assert cfg.branch_prefix == "bot/issue-"
    assert cfg.max_model_calls == 10
    assert cfg.max_total_tokens == 5000
    assert cfg.output_per_mtok == 9.0


def test_empty_allowlist_is_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, "allowed_users = []\n"))


def test_bad_attempts_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, 'allowed_users = ["a"]\nmax_attempts = 0\n'))


def test_trigger_must_not_be_an_at_mention(tmp_path):
    # An @word pings whichever GitHub user owns that name.
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, 'allowed_users = ["a"]\ntrigger = "@agy"\n'))


def test_config_is_frozen(tmp_path):
    cfg = load_config(write(tmp_path, 'allowed_users = ["a"]\n'))
    assert isinstance(cfg, Config)
    with pytest.raises(Exception):
        cfg.model = "other"
