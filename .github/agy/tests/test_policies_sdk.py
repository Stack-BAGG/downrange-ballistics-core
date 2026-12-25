"""Checks our policy list against the real SDK's enforcer. Skipped without the SDK."""
import asyncio

import pytest

antigravity = pytest.importorskip("google.antigravity")
from google.antigravity import hooks, types  # noqa: E402
from google.antigravity.hooks import policy as sdk_policy  # noqa: E402

from agy_dispatch.agent_runner import build_policies  # noqa: E402

WS = "/w/repo"


def decide(name, **args):
    hook = sdk_policy.enforce(build_policies(WS, (".github/", ".git/")))
    call = types.ToolCall(name=name, args=args,
                          canonical_path=next((v for v in args.values() if isinstance(v, str)), None))
    return asyncio.run(hook.run(hooks.HookContext(), call)).allow


def test_edit_in_repo_allowed():
    assert decide("edit_file", TargetFile="/w/repo/src/drag.cpp")


def test_edit_workflow_denied():
    assert not decide("edit_file", TargetFile="/w/repo/.github/workflows/agy.yml")


def test_create_in_git_dir_denied():
    assert not decide("create_file", TargetFile="/w/repo/.git/hooks/pre-commit")


def test_view_allowed():
    assert decide("view_file", path="/w/repo/README.md")


@pytest.mark.parametrize("tool", ["run_command", "read_url_content", "search_web",
                                  "invoke_subagent", "generate_image", "run_workflow"])
def test_everything_else_denied(tool):
    assert not decide(tool, CommandLine="curl example.com")
