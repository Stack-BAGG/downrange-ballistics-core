from agy_dispatch.verify import CommandResult, build_argv, run_verify, sync_argvs


def test_build_argv_without_user_uses_clean_env():
    argv = build_argv("ctest", run_as=None, path="/usr/bin")
    assert argv[:3] == ["env", "-i", "PATH=/usr/bin"]
    assert argv[-3:] == ["bash", "-c", "ctest"]


def test_build_argv_with_user_uses_sudo():
    argv = build_argv("ctest", run_as="agyverify", path="/usr/bin")
    assert argv[:4] == ["sudo", "-n", "-u", "agyverify"]
    assert "env" in argv and "-i" in argv
    assert argv[-1] == "ctest"


def test_run_verify_stops_at_first_failure():
    calls = []

    def runner(argv, cwd, timeout):
        calls.append(argv[-1])
        code = 1 if argv[-1] == "b" else 0
        return CommandResult(argv[-1], code, f"out-{argv[-1]}")

    results = run_verify(["a", "b", "c"], cwd="/w", runner=runner)
    assert calls == ["a", "b"]
    assert [r.returncode for r in results] == [0, 1]


def test_run_verify_all_pass():
    runner = lambda argv, cwd, timeout: CommandResult(argv[-1], 0, "")
    assert all(r.ok for r in run_verify(["a", "b"], cwd="/w", runner=runner))


def test_no_commands_is_vacuously_ok():
    assert run_verify([], cwd="/w", runner=None) == []


def test_sync_copies_without_git_and_keeps_ignored_build_output():
    cmds = sync_argvs("/w/repo", "/srv/agy", "agyverify")
    rsync = cmds[0]
    assert rsync[:2] == ["sudo", "-n"] and "rsync" in rsync
    assert "--delete" in rsync and "--exclude=/.git/" in rsync
    assert "--filter=:- .gitignore" in rsync
    assert rsync[-2:] == ["/w/repo/", "/srv/agy/"]
    assert cmds[1] == ["sudo", "-n", "chown", "-R", "agyverify:agyverify", "/srv/agy"]


def test_run_verify_syncs_first_and_runs_in_copy():
    seen = []

    def runner(argv, cwd, timeout):
        seen.append((argv, cwd))
        return CommandResult(argv[-1], 0, "")

    run_verify(["ctest"], cwd="/w/repo", runner=runner, run_as="agyverify",
               sync_dir="/srv/agy")
    assert "rsync" in seen[0][0]
    assert seen[-1][1] == "/srv/agy"


def test_failed_sync_is_reported_and_stops():
    def runner(argv, cwd, timeout):
        return CommandResult(argv[-1], 23 if "rsync" in argv else 0, "rsync error")

    res = run_verify(["ctest"], cwd="/w", runner=runner, run_as="u", sync_dir="/s")
    assert len(res) == 1 and not res[0].ok and res[0].command == "sync workspace"
