from agy_poller.verify import CommandResult, build_argv, run_verify


def test_build_argv_uses_clean_env():
    argv = build_argv("ctest", path="/usr/bin", home="/Users/b")
    assert argv[:3] == ["env", "-i", "PATH=/usr/bin"]
    assert "HOME=/Users/b" in argv
    assert argv[-3:] == ["bash", "-c", "ctest"]


def test_run_verify_stops_at_first_failure():
    calls = []

    def runner(argv, cwd, timeout):
        calls.append(argv[-1])
        return CommandResult(argv[-1], 1 if argv[-1] == "b" else 0, "")

    results = run_verify(["a", "b", "c"], cwd="/w", runner=runner)
    assert calls == ["a", "b"]
    assert [r.returncode for r in results] == [0, 1]


def test_no_commands():
    assert run_verify([], cwd="/w", runner=None) == []
