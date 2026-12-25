"""Token usage and a cost estimate from configured per-million-token prices."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Pricing:
    input_per_mtok: float
    cached_input_per_mtok: float
    output_per_mtok: float


@dataclass(frozen=True)
class Usage:
    prompt: int = 0
    cached: int = 0
    output: int = 0
    thoughts: int = 0

    @property
    def total(self) -> int:
        return self.prompt + self.output + self.thoughts

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(self.prompt + other.prompt, self.cached + other.cached,
                     self.output + other.output, self.thoughts + other.thoughts)

    @classmethod
    def from_sdk(cls, meta) -> "Usage":
        if meta is None:
            return cls()
        get = lambda name: int(getattr(meta, name, 0) or 0)
        return cls(get("prompt_token_count"), get("cached_content_token_count"),
                   get("candidates_token_count"), get("thoughts_token_count"))


def estimate_cost(u: Usage, price: Pricing) -> float:
    uncached = max(u.prompt - u.cached, 0)
    return (uncached * price.input_per_mtok
            + u.cached * price.cached_input_per_mtok
            + (u.output + u.thoughts) * price.output_per_mtok) / 1_000_000
