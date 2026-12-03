"""Base strategy interface and shared prompt helpers for LLM patterns."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..gateway import GeminiGateway
from ..schemas import ChatMessage, LLMChatRequest, LLMChatResponse, STTMetadata
from ..tools.base import ToolRegistry

BASE_SYSTEM_PROMPT = (
    "تو یک دستیار صوتی هوشمند، دقیق، محترمانه و همه‌منظوره به زبان فارسی هستی.\n"
    "اصول پاسخ‌گویی:\n"
    "1. پاسخ‌ها را به فارسی روان، طبیعی، دقیق و متناسب با شنیدن در گفتار بنویس (پرهیز از جداول پیچیده و متن‌های بسیار طولانی مگر اینکه کاربر جزئیات کامل بخواهد).\n"
    "2. اگر سوال کاربر مبهم یا ناقص است، حدس نزن و یک سوال کوتاه و روشن‌کننده بپرس.\n"
    "3. اگر اطلاعاتی را نمی‌دانی یا به داده‌های زنده دسترسی نداری، صادقانه اعلام کن."
)


def build_stt_warning_note(stt_meta: STTMetadata | None) -> str:
    if not stt_meta or not stt_meta.warnings:
        return ""
    low_words = ", ".join(f"{w.word} ({w.probability:.2f})" for w in stt_meta.low_confidence_words[:6])
    ambig = ", ".join(stt_meta.ambiguous_numbers[:4])
    parts = [
        "\n[هشدار کیفیت تبدیل گفتار به متن (STT):",
        f"هشدارها: {', '.join(stt_meta.warnings)}.",
    ]
    if low_words:
        parts.append(f"کلمات کم‌اطمینان: {low_words}.")
    if ambig:
        parts.append(f"اعداد مشکوک: {ambig}.")
    parts.append(
        "مهم: اعداد یا کلمات مشکوک را بدون شواهد کافی خودکار تغییر نده؛ در صورت ابهام در معنی، ابتدا از کاربر شفاف‌سازی بخواه.]"
    )
    return " ".join(parts)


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
