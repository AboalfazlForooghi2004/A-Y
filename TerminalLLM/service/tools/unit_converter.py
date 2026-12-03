"""Real deterministic unit converter supporting Persian and English unit names."""
from __future__ import annotations

from typing import Any

from .base import BaseTool

# Normalized key -> (category, factor_to_base)
# Base units: meter (length), kilogram (mass), second (time), byte (data), mps (speed)
_LINEAR_UNITS: dict[str, tuple[str, float]] = {
    # Length -> meter
    "m": ("length", 1.0), "meter": ("length", 1.0), "meters": ("length", 1.0), "متر": ("length", 1.0),
    "km": ("length", 1000.0), "kilometer": ("length", 1000.0), "kilometers": ("length", 1000.0), "کیلومتر": ("length", 1000.0),
    "cm": ("length", 0.01), "centimeter": ("length", 0.01), "سانتی‌متر": ("length", 0.01), "سانتیمتر": ("length", 0.01),
    "mm": ("length", 0.001), "millimeter": ("length", 0.001), "میلی‌متر": ("length", 0.001), "میلیمتر": ("length", 0.001),
    "mile": ("length", 1609.344), "miles": ("length", 1609.344), "mi": ("length", 1609.344), "مایل": ("length", 1609.344),
    "ft": ("length", 0.3048), "foot": ("length", 0.3048), "feet": ("length", 0.3048), "فوت": ("length", 0.3048),
    "inch": ("length", 0.0254), "inches": ("length", 0.0254), "in": ("length", 0.0254), "اینچ": ("length", 0.0254),
    # Mass -> kilogram
    "kg": ("mass", 1.0), "kilogram": ("mass", 1.0), "کیلوگرم": ("mass", 1.0), "کیلو": ("mass", 1.0),
    "g": ("mass", 0.001), "gram": ("mass", 0.001), "grams": ("mass", 0.001), "گرم": ("mass", 0.001),
    "mg": ("mass", 1e-6), "milligram": ("mass", 1e-6), "میلی‌گرم": ("mass", 1e-6),
    "ton": ("mass", 1000.0), "tonne": ("mass", 1000.0), "تن": ("mass", 1000.0),
    "lb": ("mass", 0.45359237), "pound": ("mass", 0.45359237), "pounds": ("mass", 0.45359237), "پوند": ("mass", 0.45359237),
    "oz": ("mass", 0.0283495231), "ounce": ("mass", 0.0283495231), "اونس": ("mass", 0.0283495231),
    # Time -> second
    "s": ("time", 1.0), "sec": ("time", 1.0), "second": ("time", 1.0), "seconds": ("time", 1.0), "ثانیه": ("time", 1.0),
    "min": ("time", 60.0), "minute": ("time", 60.0), "minutes": ("time", 60.0), "دقیقه": ("time", 60.0),
    "h": ("time", 3600.0), "hr": ("time", 3600.0), "hour": ("time", 3600.0), "hours": ("time", 3600.0), "ساعت": ("time", 3600.0),
    "day": ("time", 86400.0), "days": ("time", 86400.0), "روز": ("time", 86400.0),
    # Data -> byte (decimal SI 1000 vs binary? standard IEC/SI: use 1024 for KB/MB/GB/TB)
    "b": ("data", 1.0), "byte": ("data", 1.0), "bytes": ("data", 1.0), "بایت": ("data", 1.0),
    "kb": ("data", 1024.0), "kilobyte": ("data", 1024.0), "کیلوبایت": ("data", 1024.0),
    "mb": ("data", 1024.0 ** 2), "megabyte": ("data", 1024.0 ** 2), "مگابایت": ("data", 1024.0 ** 2),
    "gb": ("data", 1024.0 ** 3), "gigabyte": ("data", 1024.0 ** 3), "گیگابایت": ("data", 1024.0 ** 3),
    "tb": ("data", 1024.0 ** 4), "terabyte": ("data", 1024.0 ** 4), "ترابایت": ("data", 1024.0 ** 4),
    # Speed -> m/s
    "mps": ("speed", 1.0), "m/s": ("speed", 1.0), "متر بر ثانیه": ("speed", 1.0),
    "kph": ("speed", 1000.0 / 3600.0), "km/h": ("speed", 1000.0 / 3600.0), "کیلومتر بر ساعت": ("speed", 1000.0 / 3600.0),
    "mph": ("speed", 1609.344 / 3600.0), "مایل بر ساعت": ("speed", 1609.344 / 3600.0),
}

_TEMP_ALIASES: dict[str, str] = {
    "c": "c", "celsius": "c", "°c": "c", "سانتی‌گراد": "c", "سانتیگراد": "c", "سلسیوس": "c",
    "f": "f", "fahrenheit": "f", "°f": "f", "فارنهایت": "f",
    "k": "k", "kelvin": "k", "کلوین": "k",
}


def _norm_unit(u: str) -> str:
    return " ".join(u.strip().lower().replace("ي", "ی").replace("ك", "ک").split())


def convert_units(value: float, from_unit: str, to_unit: str) -> float:
    fu = _norm_unit(from_unit)
    tu = _norm_unit(to_unit)

    if fu in _TEMP_ALIASES and tu in _TEMP_ALIASES:
        fc, tc = _TEMP_ALIASES[fu], _TEMP_ALIASES[tu]
        if fc == "c":
            c_val = value
        elif fc == "f":
            c_val = (value - 32.0) * (5.0 / 9.0)
        else:
            c_val = value - 273.15

        if tc == "c":
            res = c_val
        elif tc == "f":
            res = (c_val * 9.0 / 5.0) + 32.0
        else:
            res = c_val + 273.15
        return round(res, 6)

    if fu not in _LINEAR_UNITS or tu not in _LINEAR_UNITS:
        raise ValueError(f"Unsupported unit conversion: {from_unit} -> {to_unit}")

    f_cat, f_fac = _LINEAR_UNITS[fu]
    t_cat, t_fac = _LINEAR_UNITS[tu]
    if f_cat != t_cat:
        raise ValueError(f"Incompatible unit categories: {from_unit} ({f_cat}) vs {to_unit} ({t_cat})")

    res = (value * f_fac) / t_fac
    return round(res, 6)


class UnitConversionTool(BaseTool):
    name = "unit_conversion"
    description = "تبدیل واحدهای طول، جرم/وزن، دما، زمان، حجم داده و سرعت."
    parameters_schema = {
        "type": "object",
        "properties": {
            "value": {"type": "number", "description": "مقدار عددی ورودی"},
            "from_unit": {"type": "string", "description": "واحد مبدأ مثل km، kg، c، mb یا کیلومتر"},
            "to_unit": {"type": "string", "description": "واحد مقصد مثل m، g، f، gb یا متر"},
        },
        "required": ["value", "from_unit", "to_unit"],
    }

    def run(self, value: float = 0.0, from_unit: str = "", to_unit: str = "", **_: Any) -> dict[str, Any]:
        converted = convert_units(float(value), from_unit, to_unit)
        return {
            "input_value": value,
            "from_unit": from_unit,
            "to_unit": to_unit,
            "result": converted,
        }
