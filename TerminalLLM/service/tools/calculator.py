"""Safe AST-based mathematical expression evaluator."""
from __future__ import annotations

import ast
import math
import operator
from typing import Any

from .base import BaseTool

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩×÷−", "01234567890123456789*/-")
_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_FUNCS = {
    "abs": abs,
    "round": round,
    "sqrt": math.sqrt,
    "pow": pow,
}


def safe_eval_math(expression: str) -> float | int:
    cleaned = expression.translate(_DIGIT_MAP).replace(",", "").replace("٬", "").strip()
    if not cleaned or len(cleaned) > 200:
        raise ValueError("Invalid or overly long expression")

    node = ast.parse(cleaned, mode="eval").body

    def _eval(n: ast.AST) -> float | int:
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Pow):
                base = _eval(n.left)
                exp = _eval(n.right)
                if abs(exp) > 1000:
                    raise ValueError("Exponent out of safe bounds")
                return base ** exp
            if type(n.op) in _BIN_OPS:
                left = _eval(n.left)
                right = _eval(n.right)
                if isinstance(n.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
                    raise ValueError("Division by zero")
                return _BIN_OPS[type(n.op)](left, right)
            raise ValueError("Unsupported binary operator")
        if isinstance(n, ast.UnaryOp):
            if isinstance(n.op, ast.USub):
                return -_eval(n.operand)
            if isinstance(n.op, ast.UAdd):
                return +_eval(n.operand)
            raise ValueError("Unsupported unary operator")
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS:
            args = [_eval(a) for a in n.args]
            return _FUNCS[n.func.id](*args)
        raise ValueError("Unsupported syntax in math expression")

    result = _eval(node)
    if isinstance(result, float) and result.is_integer():
        return int(result)
    return round(result, 8) if isinstance(result, float) else result


class CalculatorTool(BaseTool):
    name = "calculator"
    description = "محاسبه دقیق عبارات ریاضی (جمع، تفریق، ضرب، تقسیم، توان، جذر و درصد)."
    parameters_schema = {
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "عبارت ریاضی عددی مانند (1250 * 0.15) + 400",
            }
        },
        "required": ["expression"],
    }

    def run(self, expression: str = "", **_: Any) -> dict[str, Any]:
        value = safe_eval_math(expression)
        return {"expression": expression, "result": value}
