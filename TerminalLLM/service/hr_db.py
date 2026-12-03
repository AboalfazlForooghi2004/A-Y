"""SQLite database of fake employees, their leave balances, off days, and leave requests."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from typing import Any

from .tools.datetime_tool import gregorian_to_jalali
from shared.schemas import EMPLOYEE_SESSION_SECONDS

_SERVICE_DIR = Path(__file__).resolve().parent
_DEFAULT_DB_PATH = _SERVICE_DIR / "hr_users.db"
_PERSIAN_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_PERSIAN_WEEKDAYS = {
    5: "شنبه",
    6: "یکشنبه",
    0: "دوشنبه",
    1: "سه‌شنبه",
    2: "چهارشنبه",
    3: "پنج‌شنبه",
    4: "جمعه",
}
_JALALI_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]


def _tehran_today():
    tz = timezone(timedelta(hours=3, minutes=30), name="IRST")
    return datetime.now(tz).date()


def _format_jalali(d) -> tuple[str, str, str]:
    jy, jm, jd = gregorian_to_jalali(d.year, d.month, d.day)
    wday = _PERSIAN_WEEKDAYS[d.weekday()]
    return f"{jy:04d}/{jm:02d}/{jd:02d}", f"{wday} {jd} {_JALALI_MONTHS[jm - 1]} {jy}", wday


def normalize_employee_id(employee_id: str | None, fallback: str = "1042") -> str:
    cleaned = str(employee_id or "").translate(_PERSIAN_DIGIT_MAP).strip()
    return cleaned or fallback


class HRDatabase:
    """Thread-safe SQLite store for company employees, off days, and leave requests."""

    def __init__(self, db_path: Path | None = None):
        env_path = os.getenv("HR_DB_PATH", "").strip()
        self.db_path = db_path or (Path(env_path) if env_path else _DEFAULT_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_and_seed()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_and_seed(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS employees (
                    employee_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    role TEXT NOT NULL,
                    manager_name TEXT NOT NULL,
                    annual_leave_quota INTEGER NOT NULL DEFAULT 26,
                    used_leave_days INTEGER NOT NULL DEFAULT 0,
                    remaining_leave_days INTEGER NOT NULL,
                    carryover_days INTEGER NOT NULL DEFAULT 0,
                    sick_days_used INTEGER NOT NULL DEFAULT 0,
                    is_default_user INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS employee_off_days (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    employee_id TEXT NOT NULL,
                    gregorian_date TEXT NOT NULL,
                    jalali_date TEXT NOT NULL,
                    jalali_readable TEXT NOT NULL,
                    weekday_fa TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_emp_off_unique
                    ON employee_off_days(employee_id, gregorian_date, kind);
                CREATE TABLE IF NOT EXISTS leave_requests (
                    tracking_code TEXT PRIMARY KEY,
                    employee_id TEXT NOT NULL,
                    leave_type TEXT NOT NULL,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    days_count INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS employee_sessions (
                    token_hash TEXT PRIMARY KEY,
                    employee_id TEXT NOT NULL REFERENCES employees(employee_id),
                    expires_at REAL NOT NULL
                );
                """
            )
            count = self._conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
            if count == 0:
                self._seed_locked()
            self._conn.commit()

    def _seed_locked(self) -> None:
        employees = [
            ("1042", "سارا احمدی", "فروش", "کارشناس فروش", "مریم کریمی", 26, 15, 11, 3, 1, 1),
            ("1085", "علی رضایی", "فنی و مهندسی", "توسعه‌دهنده ارشد نرم‌افزار", "امیر شریفی", 26, 8, 18, 5, 2, 0),
            ("1107", "نگار حسینی", "منابع انسانی", "کارشناس جذب و استخدام", "سپیده بهرامی", 26, 20, 6, 2, 0, 0),
            ("1015", "محمدحسین کریمی", "مالی و حسابداری", "حسابدار ارشد", "محسن محمدی", 26, 5, 21, 4, 0, 0),
            ("1203", "زهرا نادری", "پشتیبانی مشتریان", "سرپرست پشتیبانی", "مریم کریمی", 26, 24, 2, 0, 3, 0),
        ]
        self._conn.executemany(
            """
            INSERT INTO employees (
                employee_id, full_name, department, role, manager_name,
                annual_leave_quota, used_leave_days, remaining_leave_days,
                carryover_days, sick_days_used, is_default_user
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            employees,
        )

        today = _tehran_today()
        # Offset-based & notable dates so relative checks around "today/next week" always have realistic entries
        def make_entry(emp_id: str, d, kind: str, title: str, status: str):
            j_date, j_read, wday = _format_jalali(d)
            return (emp_id, d.isoformat(), j_date, j_read, wday, kind, title, status)

        off_rows = [
            make_entry("*", today + timedelta(days=12), "company_holiday", "تعطیلی اعلام‌شده شرکت (هفته سوم)", "تعطیل رسمی/شرکتی"),
            make_entry("1042", today + timedelta(days=6), "approved_leave", "مرخصی استحقاقی", "تایید شده"),
            make_entry("1042", today - timedelta(days=8), "approved_leave", "مرخصی استحقاقی", "تایید شده"),
            make_entry("1085", today + timedelta(days=3), "approved_leave", "مرخصی استحقاقی", "تایید شده"),
            make_entry("1085", today - timedelta(days=4), "sick_leave", "مرخصی استعلاجی", "تایید شده"),
            make_entry("1107", today + timedelta(days=4), "approved_leave", "مرخصی استحقاقی", "تایید شده"),
            make_entry("1015", today + timedelta(days=9), "approved_leave", "مرخصی استحقاقی", "تایید شده"),
            make_entry("1203", today + timedelta(days=2), "approved_leave", "مرخصی ساعتی/روزانه", "تایید شده"),
        ]
        # Preserve the canonical 18 Azar 1405 (2026-12-09) approved leave and 24 Azar (2026-12-15) holiday if distinct
        from datetime import date
        canonical_rows = [
            make_entry("*", date(2026, 12, 15), "company_holiday", "تعطیلی شرکت (۲۴ آذر)", "تعطیل رسمی/شرکتی"),
            make_entry("1042", date(2026, 12, 9), "approved_leave", "مرخصی استحقاقی (۱۸ آذر)", "تایید شده"),
        ]
        for row in off_rows + canonical_rows:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO employee_off_days (
                    employee_id, gregorian_date, jalali_date, jalali_readable, weekday_fa, kind, title, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                row,
            )

    def get_default_employee_id(self) -> str:
        with self._lock:
            row = self._conn.execute(
                "SELECT employee_id FROM employees WHERE is_default_user = 1 LIMIT 1"
            ).fetchone()
            return row["employee_id"] if row else "1042"

    def get_employee(self, employee_id: str | None) -> dict[str, Any] | None:
        emp = normalize_employee_id(employee_id, fallback=self.get_default_employee_id())
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM employees WHERE employee_id = ?", (emp,)
            ).fetchone()
            return dict(row) if row else None

    def list_employees(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM employees ORDER BY employee_id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def create_employee_session(self, employee_id: str) -> str | None:
        employee_id = normalize_employee_id(employee_id, fallback="")
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM employee_sessions WHERE expires_at <= ?", (now,))
            result = self._conn.execute(
                """
                INSERT INTO employee_sessions (token_hash, employee_id, expires_at)
                SELECT ?, employee_id, ? FROM employees WHERE employee_id = ?
                """,
                (sha256(token.encode()).hexdigest(), now + EMPLOYEE_SESSION_SECONDS, employee_id),
            )
        return token if result.rowcount else None

    def get_session_employee(self, token: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT employees.* FROM employees
                JOIN employee_sessions USING (employee_id)
                WHERE token_hash = ? AND expires_at > ?
                """,
                (sha256(token.encode()).hexdigest(), time.time()),
            ).fetchone()
        return dict(row) if row else None

    def revoke_employee_session(self, token: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM employee_sessions WHERE token_hash = ?",
                (sha256(token.encode()).hexdigest(),),
            )

    def get_employee_calendar(self, employee_id: str, days_ahead: int = 30) -> dict[str, Any]:
        emp = normalize_employee_id(employee_id)
        today = _tehran_today()
        end_day = today + timedelta(days=max(7, days_ahead))

        fridays: list[dict[str, str]] = []
        cursor = today
        while cursor <= end_day:
            if cursor.weekday() == 4:  # Friday in Python: Mon=0..Fri=4
                j_date, j_read, _ = _format_jalali(cursor)
                fridays.append({"gregorian_date": cursor.isoformat(), "jalali_date": j_date, "label": j_read})
            cursor += timedelta(days=1)

        with self._lock:
            off_rows = self._conn.execute(
                """
                SELECT * FROM employee_off_days
                WHERE employee_id IN (?, '*')
                ORDER BY gregorian_date ASC
                """,
                (emp,),
            ).fetchall()
            req_rows = self._conn.execute(
                """
                SELECT * FROM leave_requests
                WHERE employee_id = ?
                ORDER BY created_at DESC
                """,
                (emp,),
            ).fetchall()

        company_holidays = []
        employee_off_days = []
        for r in off_rows:
            item = {
                "gregorian_date": r["gregorian_date"],
                "jalali_date": r["jalali_date"],
                "jalali_readable": r["jalali_readable"],
                "weekday_fa": r["weekday_fa"],
                "kind": r["kind"],
                "title": r["title"],
                "status": r["status"],
            }
            if r["employee_id"] == "*":
                company_holidays.append(item)
            else:
                employee_off_days.append(item)

        j_today, j_today_read, wday_today = _format_jalali(today)
        tomorrow = today + timedelta(days=1)
        j_tmr, j_tmr_read, wday_tmr = _format_jalali(tomorrow)

        return {
            "today": {
                "gregorian_date": today.isoformat(),
                "jalali_date": j_today,
                "jalali_readable": j_today_read,
                "weekday_fa": wday_today,
                "is_working_day": today.weekday() != 4,
            },
            "tomorrow": {
                "gregorian_date": tomorrow.isoformat(),
                "jalali_date": j_tmr,
                "jalali_readable": j_tmr_read,
                "weekday_fa": wday_tmr,
                "is_working_day": tomorrow.weekday() != 4,
            },
            "working_days_rule": "روزهای کاری شرکت شنبه تا پنج‌شنبه است و جمعه‌ها تعطیل هستند.",
            "upcoming_fridays_off": fridays,
            "company_holidays": company_holidays,
            "registered_off_days": employee_off_days,
            "submitted_requests": [dict(r) for r in req_rows],
        }

    def create_leave_request(
        self,
        *,
        employee_id: str,
        leave_type: str,
        start_date: str,
        end_date: str,
        days_count: int = 1,
    ) -> dict[str, Any]:
        emp = normalize_employee_id(employee_id)
        with self._lock:
            existing = self._conn.execute(
                "SELECT COUNT(*) FROM leave_requests WHERE employee_id = ?", (emp,)
            ).fetchone()[0]
            tracking_code = f"REQ-{emp}-{existing + 1:02d}"
            created_at = datetime.now(timezone(timedelta(hours=3, minutes=30))).isoformat()
            self._conn.execute(
                """
                INSERT INTO leave_requests (
                    tracking_code, employee_id, leave_type, start_date, end_date, days_count, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (tracking_code, emp, leave_type, start_date, end_date, max(1, days_count), "ثبت و در انتظار تایید مدیر", created_at),
            )
            self._conn.commit()
        return {
            "status": "submitted",
            "tracking_code": tracking_code,
            "employee_id": emp,
            "leave_type": leave_type,
            "start_date": start_date,
            "end_date": end_date,
            "created_at": created_at,
        }


_DEFAULT_HR_DB: HRDatabase | None = None
_DB_INIT_LOCK = threading.Lock()


def get_hr_db() -> HRDatabase:
    global _DEFAULT_HR_DB
    env_path = os.getenv("HR_DB_PATH", "").strip()
    desired = Path(env_path) if env_path else _DEFAULT_DB_PATH
    if _DEFAULT_HR_DB is None or _DEFAULT_HR_DB.db_path != desired:
        with _DB_INIT_LOCK:
            if _DEFAULT_HR_DB is None or _DEFAULT_HR_DB.db_path != desired:
                if _DEFAULT_HR_DB is not None:
                    _DEFAULT_HR_DB.close()
                _DEFAULT_HR_DB = HRDatabase(desired)
    return _DEFAULT_HR_DB
