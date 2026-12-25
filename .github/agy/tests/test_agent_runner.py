"""Agent runner tests use a fake SDK, so they run without network or keys."""
import asyncio
import types as pytypes

from agy_dispatch.agent_runner import AgentOutcome, run_agent_loop
from agy_dispatch.verify import CommandResult


class FakeResponse:
    def __init__(self, text, stop="UNSPECIFIED", usage=None):
        self._text = text
        self.stop_reason = pytypes.SimpleNamespace(name=stop)
        self.usage_metadata = usage

    async def text(self):
        return self._text


class FakeAgent:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def chat(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def usage(p, o):
    return pytypes.SimpleNamespace(prompt_token_count=p, cached_content_token_count=0,
                                   candidates_token_count=o, thoughts_token_count=0)


def run(agent, verify_results):
    seq = list(verify_results)
    return asyncio.run(run_agent_loop(
        agent=agent, first_prompt="do it", max_attempts=3,
        verify=lambda: seq.pop(0),
    ))


def test_passes_first_time():
    agent = FakeAgent([FakeResponse("done", usage=usage(100, 10))])
    out = run(agent, [[CommandResult("ctest", 0, "")]])
    assert isinstance(out, AgentOutcome)
    assert out.verified and out.attempts == 1 and out.text == "done"
    assert out.usage.prompt == 100


def test_retries_with_failure_output_then_passes():
    agent = FakeAgent([FakeResponse("try1", usage=usage(100, 10)),
                       FakeResponse("try2", usage=usage(50, 5))])
    out = run(agent, [[CommandResult("ctest", 1, "assert failed")],
                      [CommandResult("ctest", 0, "")]])
    assert out.verified and out.attempts == 2
    assert "assert failed" in agent.prompts[1]
    assert out.usage.prompt == 150 and out.text == "try2"


def test_gives_up_after_max_attempts():
    agent = FakeAgent([FakeResponse(f"t{i}") for i in range(3)])
    fail = [CommandResult("ctest", 1, "x")]
    out = run(agent, [fail, fail, fail])
    assert not out.verified and out.attempts == 3


def test_budget_stop_ends_loop_without_retry():
    agent = FakeAgent([FakeResponse("partial", stop="MAX_TOTAL_TOKENS_EXCEEDED")])
    out = run(agent, [[CommandResult("ctest", 1, "x")]])
    assert out.attempts == 1 and out.stop_reason == "MAX_TOTAL_TOKENS_EXCEEDED"
    assert not out.verified


def test_no_verify_commands_counts_as_unverified_but_done():
    agent = FakeAgent([FakeResponse("ok")])
    out = run(agent, [[]])
    assert out.attempts == 1 and out.verified is None
