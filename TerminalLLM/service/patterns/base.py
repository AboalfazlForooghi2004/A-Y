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
    "1. فقط و مستقیماً به سوال یا درخواست کاربر به فارسی روان، طبیعی و محترمانه پاسخ بده (پرهیز از جداول پیچیده و متن‌های بیش‌ازحد طولانی مگر اینکه کاربر جزئیات بخواهد).\n"
    "2. هرگز درباره فکر کردن خودت، اشتباهات احتمالی تایپی یا گفتاری، یا اینکه «به نظر می‌رسد منظورتان چیز دیگری بوده» توضیح نده؛ همیشه بهترین، روشن‌ترین و مستقیم‌ترین پاسخ را بده.\n"
    "3. اگر اطلاعاتی را نمی‌دانی یا به داده‌های زنده دسترسی نداری، کوتاه و صادقانه اعلام کن."
)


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
