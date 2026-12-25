from agy_poller.guards import forbidden_changes

PROTECTED = (".github/", ".git/")


def test_forbidden_changes_lists_offending_paths():
    changed = ["src/a.cpp", ".github/workflows/agy.yml", "docs/x.md"]
    assert forbidden_changes(changed, PROTECTED) == [".github/workflows/agy.yml"]


def test_forbidden_changes_empty_when_clean():
    assert forbidden_changes(["src/a.cpp"], PROTECTED) == []


def test_dotdot_paths_are_normalised():
    assert forbidden_changes(["src/../.github/x"], PROTECTED) == ["src/../.github/x"]


def test_exact_file_protection():
    assert forbidden_changes(["LICENSE", "LICENSE.md"], ("LICENSE",)) == ["LICENSE"]
