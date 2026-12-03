"""Strategy Registry for selectable LLM architectures."""
from __future__ import annotations

from .patterns.base import BaseLLMPattern
from .patterns.routing import RoutingPattern
from .patterns.single_call import SingleCallPattern
from .patterns.tool_agent import ToolAgentPattern


class PatternRegistry:
    def __init__(self) -> None:
        self._patterns: dict[str, BaseLLMPattern] = {}

    def register(self, pattern: BaseLLMPattern) -> None:
        self._patterns[pattern.name] = pattern

    def get(self, name: str) -> BaseLLMPattern:
        if name not in self._patterns:
            raise KeyError(f"Unsupported LLM pattern: {name}")
        return self._patterns[name]

    def list_names(self) -> list[str]:
        return list(self._patterns.keys())


def build_default_pattern_registry() -> PatternRegistry:
    reg = PatternRegistry()
    reg.register(SingleCallPattern())
    reg.register(RoutingPattern())
    reg.register(ToolAgentPattern())
    return reg
