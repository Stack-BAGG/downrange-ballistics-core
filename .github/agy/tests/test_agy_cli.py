import json
import subprocess

from agy_poller.agy_cli import AgyResult, Usage, build_argv, parse_result, permission_settings, run_agy


def test_build_argv_headless_json_with_timeout_and_settings():
    argv = build_argv("agy", "do x", {"permissions": {}}, timeout_s=600)
    assert argv[:3] == ["agy", "-p", "do x"]
    assert argv[argv.index("--output-format") + 1] == "json"
    assert argv[argv.index("--print-timeout") + 1] == "600s"
    assert argv[argv.index("--mode") + 1] == "accept-edits"
    assert json.loads(argv[argv.index("--settings") + 1]) == {"permissions": {}}
    assert "--sandbox" in argv
    assert "--dangerously-skip-permissions" not in argv
    assert "--conversation" not in argv


def test_build_argv_resume_and_model():
    argv = build_argv("agy", "fix", {}, timeout_s=60, conversation_id="c1", model="m")
    assert argv[argv.index("--conversation") + 1] == "c1"
    assert argv[argv.index("--model") + 1] == "m"


def test_permission_settings_denies_protected_writes_and_network():
    s = permission_settings("/w/core-7", (".github/", ".git/"), ("cmake", "ctest"))
    p = s["permissions"]
    assert "write_file(/w/core-7/.github)" in p["deny"]
    assert "write_file(/w/core-7/.git)" in p["deny"]
    assert "execute_url(*)" in p["deny"] and "read_url(*)" in p["deny"]
    assert "command(git push)" in p["deny"] and "command(gh)" in p["deny"]
    assert p["allow"] == ["command(cmake)", "command(ctest)"]
    # An "ask" rule would outrank these allows, so there must be none.
    assert "ask" not in p


def test_parse_result_success():
    out = json.dumps({"conversation_id": "c1", "status": "SUCCESS", "response": "done",
                      "usage": {"input_tokens": 100, "output_tokens": 20,
                                "thinking_tokens": 5, "cache_read_tokens": 40}})
    r = parse_result(out, returncode=0)
    assert r == AgyResult(status="SUCCESS", response="done", conversation_id="c1",
                          usage=Usage(100, 20, 5, 40), error="")
    assert r.ok and r.usage.total == 125


def test_parse_result_error():
    r = parse_result(json.dumps({"status": "ERROR", "error": "authentication required"}), 1)
    assert not r.ok and r.error == "authentication required"


def test_parse_result_garbage():
    r = parse_result("not json", 1)
    assert r.status == "INVALID_OUTPUT" and not r.ok


def test_run_agy_strips_github_tokens_from_env():
    seen = {}

    def runner(argv, cwd, timeout, env):
        seen.update(env)
        return 0, json.dumps({"status": "SUCCESS", "response": "", "usage": {}})

    run_agy(["agy"], cwd="/w", timeout_s=10, runner=runner,
            base_env={"PATH": "/bin", "HOME": "/h", "GH_TOKEN": "x", "GITHUB_TOKEN": "y"})
    assert "GH_TOKEN" not in seen and "GITHUB_TOKEN" not in seen
    assert seen["HOME"] == "/h"


def test_run_agy_timeout_becomes_status():
    def runner(argv, cwd, timeout, env):
        raise subprocess.TimeoutExpired(argv, timeout)

    r = run_agy(["agy"], cwd="/w", timeout_s=1, runner=runner, base_env={})
    assert r.status == "TIMEOUT" and not r.ok


def test_usage_adds():
    assert Usage(1, 2, 3, 4) + Usage(1, 1, 1, 1) == Usage(2, 3, 4, 5)
