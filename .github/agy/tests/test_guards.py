from agy_dispatch.guards import forbidden_changes, is_protected_write

WS = "/w/repo"
PROTECTED = (".github/", ".git/")


def test_write_inside_workspace_is_allowed():
    assert not is_protected_write({"TargetFile": "/w/repo/src/drag.cpp"}, WS, PROTECTED)


def test_write_into_github_dir_is_blocked():
    assert is_protected_write({"TargetFile": "/w/repo/.github/workflows/x.yml"}, WS, PROTECTED)


def test_relative_and_dotdot_paths_are_normalised():
    assert is_protected_write({"path": "src/../.github/agy/agy.toml"}, WS, PROTECTED)


def test_paths_outside_workspace_are_blocked():
    assert is_protected_write({"file_path": "/etc/passwd"}, WS, PROTECTED)
    assert is_protected_write({"path": "/w/repo-evil/x"}, WS, PROTECTED)


def test_file_uri_is_understood():
    assert is_protected_write({"TargetFile": "file:///w/repo/.git/config"}, WS, PROTECTED)


def test_missing_path_is_blocked():
    # If we cannot tell where a write goes, refuse it.
    assert is_protected_write({}, WS, PROTECTED)


def test_exact_file_protection():
    assert is_protected_write({"path": "/w/repo/LICENSE"}, WS, ("LICENSE",))
    assert not is_protected_write({"path": "/w/repo/LICENSE.md"}, WS, ("LICENSE",))


def test_forbidden_changes_lists_offending_paths():
    changed = ["src/a.cpp", ".github/workflows/agy.yml", "docs/x.md"]
    assert forbidden_changes(changed, PROTECTED) == [".github/workflows/agy.yml"]


def test_forbidden_changes_empty_when_clean():
    assert forbidden_changes(["src/a.cpp"], PROTECTED) == []
