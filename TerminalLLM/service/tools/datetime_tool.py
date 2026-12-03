"""Real system date & time tool with Gregorian-to-Jalali (Shamsi) conversion."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .base import BaseTool

_JALALI_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]
_PERSIAN_WEEKDAYS = {
    5: "شنبه",
    6: "یکشنبه",
    0: "دوشنبه",
    1: "سه‌شنبه",
    2: "چهارشنبه",
    3: "پنج‌شنبه",
    4: "جمعه",
}


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Convert Gregorian date to Jalali (Shamsi) date."""
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + (365 * gy)
        + ((gy2 + 3) // 4)
        - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400)
        + gd
        + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd


class CurrentDateTimeTool(BaseTool):
    name = "current_datetime"
    description = "دریافت تاریخ شمسی، تاریخ میلادی، روز هفته و ساعت دقیق فعلی سیستم."
    parameters_schema = {
        "type": "object",
        "properties": {
            "timezone_name": {
                "type": "string",
                "description": "نام منطقه زمانی IANA مثل Asia/Tehran یا UTC",
            }
        },
        "required": [],
    }

    def run(self, timezone_name: str = "Asia/Tehran", **_: Any) -> dict[str, Any]:
        tz_name = (timezone_name or "Asia/Tehran").strip()
        try:
            tz = ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            if tz_name == "Asia/Tehran":
                tz = timezone(timedelta(hours=3, minutes=30), name="IRST")
            else:
                tz = timezone.utc
                tz_name = "UTC"
        now = datetime.now(tz)
        jy, jm, jd = gregorian_to_jalali(now.year, now.month, now.day)
        return {
            "timezone": tz_name,
            "weekday_fa": _PERSIAN_WEEKDAYS[now.weekday()],
            "jalali_date": f"{jy:04d}/{jm:02d}/{jd:02d}",
            "jalali_readable": f"{_PERSIAN_WEEKDAYS[now.weekday()]} {jd} {_JALALI_MONTHS[jm - 1]} {jy}",
            "gregorian_date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M:%S"),
            "iso": now.isoformat(),
        }
