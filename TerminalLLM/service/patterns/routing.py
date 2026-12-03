"""Pattern 4: Internal LLM Routing (general_question | reasoning | tool_required | clarification_required)."""
from __future__ import annotations

import json
import re
import time
from typing import Any

from ..gateway import GeminiGateway
from ..schemas import LLMChatRequest, LLMChatResponse, LLMRoute, ModelInfo, TokenUsage, ToolCallRecord
from ..speech_formatter import format_for_speech
from ..tools.base import ToolRegistry
from .base import BaseLLMPattern, build_contents, build_stt_warning_note, build_system_prompt
from .tool_agent import run_tool_loop

_ROUTER_PROMPT = (
    "تو مسیریاب داخلی (LLM Router) برای یک دستیار صوتی فارسی و دستیار امور کارکنان شرکت نمونه هستی.\n"
    "درخواست کاربر را بررسی کن و دقیقاً یکی از ۴ مسیر زیر را انتخاب کن:\n"
    "- general_question: سوال عمومی یا سوال ساده آیین‌نامه (مرخصی/ماموریت/هزینه بدون نیاز به ابزار پرسنلی یا محاسبه).\n"
    "- reasoning: مسئله تحلیلی، برنامه‌ریزی، مقایسه، منطق یا تطبیق چندمرحله‌ای قوانین آیین‌نامه.\n"
    "- tool_required: نیازمند مانده مرخصی، تقویم کاری/مرخصی‌های ثبت‌شده، ثبت مرخصی، بررسی امکان مرخصی در تاریخ‌های نسبی (امروز/فردا/پس‌فردا/هفته بعد)، جست‌وجوی دقیق بند آیین‌نامه، قیمت لحظه‌ای ارز/طلا/سکه/رمزارز، محاسبه عددی دقیق (calculator)، تاریخ/ساعت فعلی (current_datetime)، یا تبدیل واحد (unit_conversion).\n"
    "- clarification_required: درخواست کاربر به قدری مبهم یا ناقص است (مثلاً بدون تاریخ، شهر، مبلغ یا نوع مرخصی) که بدون توضیح بیشتر نمی‌توان پاسخ درست داد.\n"
    'فقط یک JSON معتبر برگردان: {"route": "...", "clarification_hint": "اگر clarification_required است سوال کوتاه فارسی"}'
)

_VALID_ROUTES: tuple[LLMRoute, ...] = (
    "general_question",
    "reasoning",
    "tool_required",
    "clarification_required",
)


def _parse_route(raw_text: str) -> tuple[LLMRoute, str]:
    m = re.search(r"\{.*\}", raw_text, re.DOTALL)
    if m:
        try:
            obj = json.loads(m.group(0))
            route_val = str(obj.get("route", "")).strip()
            hint = str(obj.get("clarification_hint", "") or "").strip()
            if route_val in _VALID_ROUTES:
                return route_val, hint  # type: ignore[return-value]
        except Exception:
            pass
    low = raw_text.lower()
    for candidate in _VALID_ROUTES:
        if candidate in low:
            return candidate, ""
    return "general_question", ""


class RoutingPattern(BaseLLMPattern):
    name = "routing"

    async def execute(
        self,
        request: LLMChatRequest,
        gateway: GeminiGateway,
        tool_registry: ToolRegistry,
    ) -> LLMChatResponse:
        t0 = time.perf_counter()
        stt_note = build_stt_warning_note(request.stt_metadata)
        router_contents = build_contents(request.history[-4:], request.text)

        r_cls = await gateway.generate(
            system_prompt=_ROUTER_PROMPT + stt_note,
            contents=router_contents,
            temperature=0.0,
            response_mime_type="application/json",
        )
        route, hint = _parse_route(r_cls.text)
        total_in = r_cls.input_tokens
        total_out = r_cls.output_tokens
        api_calls = 1
        tool_calls: list[ToolCallRecord] = []
        model_name = r_cls.model

        if route == "clarification_required" and hint:
            final_text = hint
        elif route == "tool_required":
            t_res = await run_tool_loop(
                request=request,
                gateway=gateway,
                tool_registry=tool_registry,
                stt_note=stt_note,
            )
            final_text = t_res["text"]
            total_in += t_res["input_tokens"]
            total_out += t_res["output_tokens"]
            api_calls += t_res["api_calls"]
            tool_calls = t_res["tool_calls"]
            model_name = t_res["model"]
        else:
            branch_guidance = {
                "general_question": "\nپاسخ را کوتاه، روشن و صمیمی به فارسی بنویس.",
                "reasoning": "\nمسئله را مرحله‌به‌مرحله تحلیل کن و سپس جمع‌بندی واضح بده.",
                "clarification_required": "\nدرخواست مبهم است؛ بدون حدس زدن، با ادب سوال روشن‌کننده کوتاه بپرس.",
            }[route]
            res = await gateway.generate(
                system_prompt=build_system_prompt(
                    branch_guidance + ("\n" + stt_note if stt_note else ""),
                    employee_id=request.employee_id,
                ),
                contents=build_contents(request.history, request.text),
                temperature=0.2,
            )
            final_text = res.text
            total_in += res.input_tokens
            total_out += res.output_tokens
            api_calls += 1
            model_name = res.model

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        warnings = list(request.stt_metadata.warnings) if request.stt_metadata else []

        return LLMChatResponse(
            request_id=request.request_id,
            session_id=request.session_id,
            status="ok",
            language=request.language,
            pattern="routing",
            route=route,
            text=final_text,
            spoken_text=format_for_speech(final_text),
            requires_confirmation=False,
            tool_calls=tool_calls,
            warnings=warnings,
            error_code=None,
            usage=TokenUsage(
                input_tokens=total_in,
                output_tokens=total_out,
                api_calls=api_calls,
            ),
            processing_time_ms=elapsed_ms,
            model_info=ModelInfo(provider="gemini", model=model_name),
        )
