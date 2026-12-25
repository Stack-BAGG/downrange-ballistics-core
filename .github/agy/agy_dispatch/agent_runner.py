"""Run the Antigravity agent: one task turn, then fix-up turns while checks fail.

`run_agent_loop` takes any async-context agent with `chat()`, so tests use a
fake. `build_agent` is the only place that touches the SDK.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .cost import Usage
from .guards import is_protected_write
from .prompt import SYSTEM_INSTRUCTIONS, build_retry_prompt
from .verify import CommandResult

BUDGET_STOPS = {"MAX_MODEL_CALLS_EXCEEDED", "MAX_TOOL_CALLS_EXCEEDED",
                "MAX_INPUT_TOKENS_EXCEEDED", "MAX_OUTPUT_TOKENS_EXCEEDED",
                "MAX_TOTAL_TOKENS_EXCEEDED", "QUOTA_EXHAUSTED"}


@dataclass
class AgentOutcome:
    text: str = ""
    attempts: int = 0
    verified: bool | None = None
    stop_reason: str = "UNSPECIFIED"
    usage: Usage = field(default_factory=Usage)
    last_checks: list[CommandResult] = field(default_factory=list)


def _stop_name(resp) -> str:
    sr = getattr(resp, "stop_reason", None)
    return getattr(sr, "name", None) or str(sr or "UNSPECIFIED")


async def run_agent_loop(*, agent, first_prompt: str, max_attempts: int,
                         verify: Callable[[], list[CommandResult]]) -> AgentOutcome:
    out = AgentOutcome()
    prompt = first_prompt
    async with agent as a:
        while out.attempts < max_attempts:
            out.attempts += 1
            resp = await a.chat(prompt)
            out.text = await resp.text()
            out.usage = out.usage + Usage.from_sdk(getattr(resp, "usage_metadata", None))
            out.stop_reason = _stop_name(resp)
            if out.stop_reason in BUDGET_STOPS:
                out.verified = False
                return out
            out.last_checks = verify()
            if not out.last_checks:
                out.verified = None
                return out
            if all(r.ok for r in out.last_checks):
                out.verified = True
                return out
            out.verified = False
            failures = [(r.command, r.returncode, r.output) for r in out.last_checks if not r.ok]
            prompt = build_retry_prompt(attempt=out.attempts + 1, max_attempts=max_attempts,
                                        failures=failures)
    return out


ALLOWED_READ_TOOLS = ("view_file", "list_directory", "search_directory", "find_file", "finish")
WRITE_TOOLS = ("create_file", "edit_file")


def build_policies(workspace: str, protected: tuple[str, ...]):
    """Tool policies: reads anywhere in the repo, writes outside protected paths, nothing else."""
    from google.antigravity import policy

    return [
        policy.workspace_only([workspace]),
        *[policy.deny(t, when=lambda args: is_protected_write(args, workspace, protected),
                      reason="That path is protected or outside the repository.")
          for t in WRITE_TOOLS],
        *[policy.allow(t) for t in ALLOWED_READ_TOOLS + WRITE_TOOLS],
        policy.deny_all(),
    ]


def build_agent(*, workspace: str, api_key: str, model: str, protected: tuple[str, ...],
                max_model_calls: int, max_total_tokens: int):  # pragma: no cover - needs SDK
    """Build the SDK agent. File tools only; no shell, web, subagents or images."""
    from google.antigravity import Agent, CapabilitiesConfig, LocalAgentConfig, types

    BT = types.BuiltinTools
    config = LocalAgentConfig(
        system_instructions=SYSTEM_INSTRUCTIONS,
        workspaces=[workspace],
        model=model,
        api_key=api_key,
        capabilities=CapabilitiesConfig(
            enable_subagents=False,
            enabled_tools=[BT(t) for t in ALLOWED_READ_TOOLS + WRITE_TOOLS],
        ),
        budget_config=types.BudgetConfig(max_model_calls=max_model_calls,
                                         max_total_tokens=max_total_tokens),
        policies=build_policies(workspace, protected),
    )
    return Agent(config)
