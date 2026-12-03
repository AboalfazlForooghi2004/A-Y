"""Base strategy interface and shared prompt helpers for LLM patterns."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..gateway import GeminiGateway
from ..schemas import ChatMessage, LLMChatRequest, LLMChatResponse, STTMetadata
from ..tools.base import ToolRegistry
from ..tools.company_hr import build_company_employee_context, load_all_policies_text

BASE_SYSTEM_PROMPT = (
    "تو یک دستیار صوتی هوشمند، دقیق، محترمانه و همه‌منظوره به زبان فارسی هستی که همزمان دستیار رسمی امور کارکنان «شرکت نمونه» نیز هستی.\n"
    "اصول پاسخ‌گویی:\n"
    "1. فقط و مستقیماً به سوال یا درخواست کاربر به فارسی روان، طبیعی و محترمانه پاسخ بده (پرهیز از جداول پیچیده و متن‌های بیش‌ازحد طولانی مگر اینکه کاربر جزئیات بخواهد).\n"
    "2. هرگز درباره فکر کردن خودت، اشتباهات احتمالی تایپی یا گفتاری، یا اینکه «به نظر می‌رسد منظورتان چیز دیگری بوده» توضیح نده؛ همیشه بهترین، روشن‌ترین و مستقیم‌ترین پاسخ را بده.\n"
    "3. برای سوالات مربوط به قوانین، آیین‌نامه‌ها، مرخصی، ماموریت، هزینه‌ها و امور کارکنان شرکت نمونه، فقط و فقط بر اساس آیین‌نامه‌های بارگذاری‌شده شرکت و ابزارهای پرسنلی (بر اساس هویت کاربر فعال) پاسخ بده؛ نام آیین‌نامه و شماره بند مرتبط را دقیق ذکر کن، اطلاعات ساختگی نساز، و درخواست اطلاعات کارمند دیگر را رد کن.\n"
    "4. اگر سوال شامل زمان نسبی است (امروز، فردا، پس‌فردا، هفته بعد) و ابزار `current_datetime` را در اختیار داری، حتماً اول تاریخ واقعی را از ابزار بگیر و هرگز تاریخ حدسی نگو."
)


def build_system_prompt(
    extra_guidance: str = "",
    include_company_data: bool = True,
    employee_id: str | None = None,
) -> str:
    """Assemble base prompt plus live worker identity context and policy files loaded from data/."""
    parts = [BASE_SYSTEM_PROMPT]
    if include_company_data:
        policies = load_all_policies_text()
        parts.append(build_company_employee_context(employee_id))
        if policies:
            parts.append(f"آیین‌نامه‌های رسمی شرکت نمونه (بارگذاری‌شده از فایل‌های data):\n{policies}")
    if extra_guidance:
        parts.append(extra_guidance.strip())
    return "\n\n".join(parts)


def build_stt_warning_note(stt_meta: STTMetadata | None) -> str:
    # STT repair and ambiguity handling are performed upstream by the Orchestrator;
    # keep the conversational LLM focused strictly on answering the user's question.
    return ""


def build_contents(history: list[ChatMessage], current_text: str) -> list[dict[str, Any]]:
    contents: list[dict[str, Any]] = []
    for msg in history:
        role = "model" if msg.role == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": msg.content}]})
    contents.append({"role": "user", "parts": [{"text": current_text}]})
    return contents


class BaseLLMPattern(ABC):
    name: str

    @abstractmethod
    async def execute(
        self,
        request: LLMChatRequest,
        gateway: GeminiGateway,
        tool_registry: ToolRegistry,
    ) -> LLMChatResponse:
        """Process a chat request and return the unified LLMChatResponse."""
