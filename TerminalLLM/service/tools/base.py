"""Extensible tool interface and registry for Gemini function calling."""
from __future__ import annotations

from abc import ABC, abstractmethod
import time
from typing import Any

from ..schemas import ToolCallRecord


class BaseTool(ABC):
    name: str
    description: str
    parameters_schema: dict[str, Any]

    def declaration(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters_schema,
        }

    @abstractmethod
    def run(self, **kwargs: Any) -> dict[str, Any]:
        """Execute tool deterministically and return structured result."""


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def list_names(self) -> list[str]:
        return list(self._tools.keys())

    def declarations(self) -> list[dict[str, Any]]:
        return [t.declaration() for t in self._tools.values()]

    def execute(self, name: str, arguments: dict[str, Any] | None = None) -> tuple[dict[str, Any], ToolCallRecord]:
        args = arguments or {}
        t0 = time.perf_counter()
        tool = self._tools.get(name)
        if tool is None:
            dur = round((time.perf_counter() - t0) * 1000.0, 3)
            res = {"error": f"Unknown tool: {name}"}
            return res, ToolCallRecord(name=name, arguments=args, result=res, duration_ms=dur, success=False)
        try:
            res = tool.run(**args)
            dur = round((time.perf_counter() - t0) * 1000.0, 3)
            ok = not (isinstance(res, dict) and res.get("error"))
            return res, ToolCallRecord(name=name, arguments=args, result=res, duration_ms=dur, success=ok)
        except Exception as exc:
            dur = round((time.perf_counter() - t0) * 1000.0, 3)
            res = {"error": str(exc)}
            return res, ToolCallRecord(name=name, arguments=args, result=res, duration_ms=dur, success=False)


def build_default_registry() -> ToolRegistry:
    from .calculator import CalculatorTool
    from .company_hr import (
        GetCalendarTool,
        GetLeaveBalanceTool,
        SearchPoliciesTool,
        SubmitLeaveRequestTool,
    )
    from .datetime_tool import CurrentDateTimeTool
    from .market_prices import MarketPricesTool
    from .unit_converter import UnitConversionTool

    reg = ToolRegistry()
    reg.register(CalculatorTool())
    reg.register(CurrentDateTimeTool())
    reg.register(UnitConversionTool())
    reg.register(MarketPricesTool())
    reg.register(SearchPoliciesTool())
    reg.register(GetLeaveBalanceTool())
    reg.register(GetCalendarTool())
    reg.register(SubmitLeaveRequestTool())
    return reg
