"""Company HR policies loader (from TerminalLLM data/*.md) and identity-scoped SQLite tools."""
from __future__ import annotations

from collections import Counter
from contextvars import ContextVar
from functools import lru_cache
import math
import os
from pathlib import Path
import re
from typing import Any

from ..hr_db import get_hr_db, normalize_employee_id
from .base import BaseTool

_TERMINAL_LLM_DIR = Path(__file__).resolve().parent.parent.parent
_POLICY_SPECS: tuple[tuple[str, str, str], ...] = (
    ("leave", "آیین‌نامه مرخصی", "3_leave_policy.md"),
    ("mission", "آیین‌نامه ماموریت", "4_mission_policy.md"),
    ("expense", "آیین‌نامه هزینه‌ها", "5_expense_policy.md"),
)

_PERSIAN_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# An empty context represents an anonymous API request.
active_employee_var: ContextVar[str | None] = ContextVar("active_employee_id", default=None)


def get_active_employee_id(explicit_override: str | None = None) -> str:
    """Resolve current authenticated/active employee ID cleanly."""
    active = active_employee_var.get()
    if active is not None:
        return normalize_employee_id(active, fallback="")
    db = get_hr_db()
    default_id = os.getenv("DEFAULT_EMPLOYEE_ID", "").strip() or db.get_default_employee_id()
    return normalize_employee_id(explicit_override, fallback=default_id)


def build_company_employee_context(employee_id: str | None = None) -> str:
    """Build live identity context from hr_users.db without any hardcoded fake date."""
    db = get_hr_db()
    active_id = get_active_employee_id(employee_id)
    emp = db.get_employee(active_id) if active_id else None
    if emp:
        identity_line = (
            f"- کاربر فعال فعلی: {emp['full_name']}، کد کارمندی {emp['employee_id']}، "
            f"واحد {emp['department']}، سمت {emp['role']}، مدیر مستقیم: {emp['manager_name']}، "
            f"مانده مرخصی استحقاقی: {emp['remaining_leave_days']} روز"
        )
    elif active_id:
        identity_line = f"- کد کارمندی فعال فعلی: {active_id} (رکورد این کد در پایگاه داده یافت نشد)"
    else:
        identity_line = "- کاربر وارد نشده است. اطلاعات پرسنلی در دسترس نیست."

    return (
        "اطلاعات هویت و قوانین پایه شرکت نمونه:\n"
        f"{identity_line}\n"
        "- روزهای کاری شرکت: شنبه تا پنج‌شنبه (جمعه‌ها و تعطیلی‌های اعلام‌شده شرکت تعطیل هستند)\n"
        "- نکته حیاتی تاریخ: تاریخ امروز در این متن ثابت نیست؛ برای هر پرسش درباره «امروز»، «فردا»، «پس‌فردا» یا امکان گرفتن مرخصی در تاریخ نسبی، حتماً اول ابزار current_datetime را صدا بزن و سپس آیین‌نامه و تقویم/مانده مرخصی را بررسی کن."
    )


def resolve_company_data_dir() -> Path:
    """Locate the policy data directory dynamically."""
    override = os.getenv("COMPANY_DATA_DIR", "").strip()
    if override:
        p = Path(override)
        if p.exists():
            return p
    for folder in ("6_tool_agent", "1_single_call", "2_rag", "4_routing"):
        candidate = _TERMINAL_LLM_DIR / folder / "data"
        if (candidate / "3_leave_policy.md").exists():
            return candidate
    return _TERMINAL_LLM_DIR / "6_tool_agent" / "data"


def normalize_fa(text: str) -> str:
    """Normalize Persian/Arabic characters, digits, and punctuation for matching."""
    text = text.translate(_PERSIAN_DIGIT_MAP)
    text = text.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    text = text.replace("آ", "ا").replace("أ", "ا").replace("إ", "ا")
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _char_ngrams(text: str, n: int = 3) -> Counter[str]:
    s = normalize_fa(text).replace(" ", "_")
    return Counter(s[i : i + n] for i in range(max(0, len(s) - n + 1)))


def _dir_signature(data_dir: Path) -> tuple[tuple[str, int], ...]:
    sig = []
    for _, _, filename in _POLICY_SPECS:
        p = data_dir / filename
        sig.append((str(p), p.stat().st_mtime_ns if p.exists() else -1))
    return tuple(sig)


@lru_cache(maxsize=4)
def _cached_policy_bundle(data_dir_str: str, _sig: tuple[tuple[str, int], ...]) -> tuple[str, tuple[dict[str, Any], ...]]:
    data_dir = Path(data_dir_str)
    full_sections: list[str] = []
    chunks: list[dict[str, Any]] = []

    for doc_id, title, filename in _POLICY_SPECS:
        path = data_dir / filename
        if not path.exists():
            continue
        raw_text = path.read_text(encoding="utf-8").strip()
        full_sections.append(f"=== {title} ===\n{raw_text}")

        parts = re.split(r"(?=\*\*بند\s+[^*]+\*\*)", raw_text)
        intro_lines: list[str] = []
        doc_count = 0
        for part in parts:
            part = part.strip()
            if not part:
                continue
            match = re.match(r"^\*\*بند\s+([^·*]+)", part)
            if not match:
                lines = [ln for ln in part.splitlines() if not ln.strip().startswith("#")]
                if lines:
                    intro_lines.extend(lines)
                continue
            doc_count += 1
            clause_num = match.group(1).strip()
            full_chunk = f"[{title} | بند {clause_num}]\n{part}"
            if intro_lines and clause_num in ("۱", "1"):
                full_chunk = f"[{title} | مقدمه و بند {clause_num}]\n" + "\n".join(intro_lines) + "\n\n" + part
            chunks.append(
                {
                    "id": f"{doc_id}_b{doc_count}",
                    "doc_id": doc_id,
                    "policy": title,
                    "clause": f"بند {clause_num}",
                    "text": full_chunk,
                    "tokens": Counter(normalize_fa(full_chunk).split()),
                    "ngrams": _char_ngrams(full_chunk, 3),
                }
            )

    return "\n\n".join(full_sections), tuple(chunks)


def load_all_policies_text() -> str:
    """Return full formatted policy markdown contents loaded from disk."""
    data_dir = resolve_company_data_dir()
    full_text, _ = _cached_policy_bundle(str(data_dir), _dir_signature(data_dir))
    return full_text


def search_policy_clauses(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """Hybrid BM25-like word + char-3gram search across company policy clauses."""
    data_dir = resolve_company_data_dir()
    _, chunks = _cached_policy_bundle(str(data_dir), _dir_signature(data_dir))
    if not chunks:
        return []

    q_tokens = normalize_fa(query).split()
    q_ngrams = _char_ngrams(query, 3)
    n_docs = len(chunks)

    df: Counter[str] = Counter()
    for c in chunks:
        for tok in c["tokens"]:
            df[tok] += 1

    scored: list[tuple[float, dict[str, Any]]] = []
    for c in chunks:
        word_score = 0.0
        for tok in q_tokens:
            if tok in c["tokens"]:
                idf = math.log((n_docs + 1) / (df[tok] + 0.5)) + 1.0
                word_score += idf * (1.0 + math.log(c["tokens"][tok]))

        dot = sum(min(q_ngrams[g], c["ngrams"][g]) for g in q_ngrams)
        ngram_score = dot / (sum(q_ngrams.values()) or 1)
        total_score = word_score + 2.5 * ngram_score
        scored.append((total_score, c))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "id": c["id"],
            "policy": c["policy"],
            "clause": c["clause"],
            "score": round(score, 3),
            "text": c["text"],
        }
        for score, c in scored[:top_k]
    ]


def _check_employee_access(requested_employee_id: str | None) -> tuple[str, dict[str, Any] | None, dict[str, Any] | None]:
    """Validate requested employee_id against the active user's identity."""
    db = get_hr_db()
    active_id = get_active_employee_id()
    if not active_id:
        return "", None, {"error": "برای دسترسی به اطلاعات پرسنلی وارد شوید."}
    requested = normalize_employee_id(requested_employee_id, fallback=active_id)
    if requested != active_id:
        active_emp = db.get_employee(active_id)
        active_label = f"{active_id} ({active_emp['full_name']})" if active_emp else active_id
        return requested, None, {
            "error": (
                f"دسترسی غیرمجاز: شما با هویت کارمند {active_label} وارد شده‌اید "
                "و فقط مجاز به مشاهده یا ثبت اطلاعات پرسنلی خودتان هستید."
            ),
            "active_employee_id": active_id,
            "requested_employee_id": requested,
        }
    emp = db.get_employee(active_id)
    if emp is None:
        return requested, None, {
            "error": f"کارمند با کد {active_id} در پایگاه داده یافت نشد.",
            "active_employee_id": active_id,
        }
    return requested, emp, None


class SearchPoliciesTool(BaseTool):
    name = "search_policies"
    description = (
        "جست‌وجوی بندهای دقیق آیین‌نامه‌های شرکت نمونه "
        "(آیین‌نامه مرخصی، آیین‌نامه ماموریت، آیین‌نامه هزینه‌ها)."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "عبارت یا موضوع جست‌وجو به فارسی (مثلاً سقف هزینه آموزش یا مهلت ثبت مرخصی)",
            }
        },
        "required": ["query"],
    }

    def run(self, query: str = "", **_: Any) -> dict[str, Any]:
        matches = search_policy_clauses(query or "مرخصی", top_k=5)
        return {
            "query": query,
            "matches_count": len(matches),
            "clauses": matches,
        }


class GetLeaveBalanceTool(BaseTool):
    name = "get_leave_balance"
    description = (
        "دریافت مشخصات پرسنلی و مانده مرخصی کارمند فعلی از پایگاه داده (hr_users.db). "
        "دسترسی فقط برای کد کارمندی خودِ کاربر فعال مجاز است."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "employee_id": {
                "type": "string",
                "description": "کد کارمندی (در صورت خالی گذاشتن، برای کاربر فعال فعلی خوانده می‌شود)",
            }
        },
        "required": [],
    }

    def run(self, employee_id: str | None = None, **_: Any) -> dict[str, Any]:
        _, emp, err = _check_employee_access(employee_id)
        if err:
            return err
        assert emp is not None
        return {
            "employee_id": emp["employee_id"],
            "employee_name": emp["full_name"],
            "department": emp["department"],
            "role": emp["role"],
            "manager_name": emp["manager_name"],
            "annual_entitlement_days": emp["annual_leave_quota"],
            "used_leave_days": emp["used_leave_days"],
            "remaining_leave_days": emp["remaining_leave_days"],
            "carryover_days": emp["carryover_days"],
            "sick_days_used": emp["sick_days_used"],
            "summary": (
                f"مانده مرخصی استحقاقی کارمند {emp['employee_id']} "
                f"({emp['full_name']}، واحد {emp['department']}): {emp['remaining_leave_days']} روز"
            ),
        }


class GetCalendarTool(BaseTool):
    name = "get_calendar"
    description = (
        "دریافت تقویم واقعی کاری، تاریخ امروز و فردا، تعطیلات شرکتی و روزهای مرخصی ثبت‌شده "
        "کاربر فعال از پایگاه داده."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "employee_id": {
                "type": "string",
                "description": "کد کارمندی (در صورت خالی گذاشتن، برای کاربر فعال فعلی خوانده می‌شود)",
            },
            "days_ahead": {
                "type": "integer",
                "description": "تعداد روز آینده برای بررسی تعطیلات (پیش‌فرض ۳۰)",
            },
        },
        "required": [],
    }

    def run(
        self,
        employee_id: str | None = None,
        days_ahead: int = 30,
        **_: Any,
    ) -> dict[str, Any]:
        emp_id, emp, err = _check_employee_access(employee_id)
        if err:
            return err
        assert emp is not None
        cal = get_hr_db().get_employee_calendar(emp_id, days_ahead=int(days_ahead or 30))
        return {
            "employee_id": emp["employee_id"],
            "employee_name": emp["full_name"],
            "department": emp["department"],
            **cal,
        }


class SubmitLeaveRequestTool(BaseTool):
    name = "submit_leave_request"
    description = (
        "ثبت نهایی درخواست مرخصی برای کاربر فعال در پایگاه داده. "
        "هرگز قبل از بررسی تاریخ واقعی/تقویم/مانده/آیین‌نامه و گرفتن تایید صریح کاربر user_confirmed=true نفرست."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "employee_id": {"type": "string", "description": "کد کارمندی کاربر فعال"},
            "leave_type": {"type": "string", "description": "نوع مرخصی (استحقاقی، ساعتی، استعلاجی...)"},
            "start_date": {"type": "string", "description": "تاریخ شروع"},
            "end_date": {"type": "string", "description": "تاریخ پایان"},
            "days_count": {"type": "integer", "description": "تعداد روز کاری مرخصی (پیش‌فرض ۱)"},
            "user_confirmed": {
                "type": "boolean",
                "description": "فقط اگر کاربر پس از دیدن جزئیات در گفتگو تایید صریح داده باشد true بگذارید.",
            },
        },
        "required": ["leave_type", "start_date", "end_date"],
    }

    def run(
        self,
        employee_id: str | None = None,
        leave_type: str = "استحقاقی",
        start_date: str = "",
        end_date: str = "",
        days_count: int = 1,
        user_confirmed: bool = False,
        **_: Any,
    ) -> dict[str, Any]:
        emp_id, emp, err = _check_employee_access(employee_id)
        if err:
            return err
        assert emp is not None
        if not user_confirmed:
            return {
                "status": "confirmation_required",
                "requires_confirmation": True,
                "message": (
                    "ثبت نهایی مرخصی بدون تایید صریح کاربر مجاز نیست. "
                    "ابتدا نوع مرخصی، تاریخ دقیق و تعداد روز را به کاربر اعلام کنید و تایید بگیرید."
                ),
            }
        if int(days_count or 1) > int(emp["remaining_leave_days"]) and "استحقاق" in (leave_type or ""):
            return {
                "error": (
                    f"مانده مرخصی استحقاقی {emp['full_name']} ({emp['remaining_leave_days']} روز) "
                    f"کمتر از تعداد روز درخواستی ({days_count} روز) است (بند ۸ آیین‌نامه مرخصی)."
                )
            }
        created = get_hr_db().create_leave_request(
            employee_id=emp_id,
            leave_type=leave_type,
            start_date=start_date,
            end_date=end_date,
            days_count=int(days_count or 1),
        )
        return {
            **created,
            "employee_name": emp["full_name"],
            "message": (
                f"درخواست مرخصی ({leave_type}) از {start_date} تا {end_date} "
                f"برای {emp['full_name']} ثبت شد. شماره پیگیری: {created['tracking_code']}"
            ),
        }
