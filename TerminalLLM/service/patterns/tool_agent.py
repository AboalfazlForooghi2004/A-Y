"""Pattern 6: Tool Agent using real Gemini function calling and real deterministic tools."""
from __future__ import annotations

import asyncio
import time
from typing import Any

from ..gateway import GeminiGateway
from ..schemas import LLMChatRequest, LLMChatResponse, ModelInfo, TokenUsage, ToolCallRecord
from ..speech_formatter import format_for_speech
from ..tools.base import ToolRegistry
from .base import BaseLLMPattern, build_contents, build_stt_warning_note, build_system_prompt

_TOOL_AGENT_GUIDANCE = (
    "ابزارهای واقعی در اختیار داری:\n"
    "- ابزارهای امور کارکنان شرکت نمونه: search_policies, get_leave_balance, get_calendar, submit_leave_request\n"
    "- ابزارهای عمومی و داده زنده: current_datetime, get_market_prices, calculator, unit_conversion\n"
    "قواعد مهم استفاده از ابزار:\n"
    "1. **تاریخ‌های نسبی (امروز، فردا، پس‌فردا، هفته بعد)** و سوال‌هایی مثل «آیا فردا می‌توانم مرخصی بگیرم؟» یا «فردا تعطیل است؟»:\n"
    "   حتماً در همان گام اول **به‌صورت هم‌زمان/کامل هم `current_datetime` و هم `get_calendar`، `get_leave_balance` و `search_policies` (مربوط به مهلت ثبت/مرخصی) را صدا بزن**. "
    "هرگز تاریخ امروز یا فردا را از حافظه حدس نزن! با نتیجه `current_datetime` و `get_calendar` ببین فردا چندم و چه روزی از هفته است (آیا جمعه/تعطیلی شرکتی است؟)، مهلت ۳ روز کاری قبل در بند ۳ آیین‌نامه مرخصی رعایت می‌شود یا نه، و مانده مرخصی کاربر چقدر است.\n"
    "2. برای سوالات مربوط به مانده مرخصی، تقویم کاری/مرخصی‌های ثبت‌شده، یا قوانین آیین‌نامه شرکت حتماً ابزار مرتبط را صدا بزن و عدد ساختگی نگو.\n"
    "3. ابزارهای تقویم، مانده و ثبت مرخصی فقط برای هویت کارمند فعال مجازند؛ درخواست برای کد کارمند دیگر را رد کن.\n"
    "4. **قاعده حیاتی ثبت مرخصی**: قبل از تایید صریح کاربر، هرگز submit_leave_request را با user_confirmed=true صدا نزن؛ ابتدا تاریخ واقعی، تقویم، مانده و بند ۳ آیین‌نامه مرخصی را بررسی کن و پس از اعلام جزئیات، تایید صریح بگیر.\n"
    "5. برای محاسبات عددی، تاریخ/ساعت فعلی سیستم، تبدیل واحد یا قیمت لحظه‌ای ارز/طلا/سکه/رمزارز حتماً ابزار مربوطه را صدا بزن و قیمت‌های بازار ایران را به فارسی روان بیان کن."
)


async def run_tool_loop(
    *,
    request: LLMChatRequest,
    gateway: GeminiGateway,
    tool_registry: ToolRegistry,
    stt_note: str = "",
    max_turns: int = 5,
) -> dict[str, Any]:
    contents = build_contents(request.history, request.text)
    declarations = tool_registry.declarations()
    system_prompt = build_system_prompt(
        _TOOL_AGENT_GUIDANCE + ("\n" + stt_note if stt_note else ""),
        employee_id=request.employee_id,
    )

    total_in = 0
    total_out = 0
    api_calls = 0
    tool_calls: list[ToolCallRecord] = []
    requires_confirmation = False
    last_model = gateway.config.gemini_model

    for _ in range(max_turns):
        res = await gateway.generate(
            system_prompt=system_prompt,
            contents=contents,
            tools=declarations,
            temperature=0.0,
        )
        total_in += res.input_tokens
        total_out += res.output_tokens
        api_calls += 1
        last_model = res.model

        contents.append({"role": "model", "parts": res.parts})

        if not res.function_calls:
            return {
                "text": res.text,
                "input_tokens": total_in,
                "output_tokens": total_out,
                "api_calls": api_calls,
                "tool_calls": tool_calls,
                "requires_confirmation": requires_confirmation,
                "model": last_model,
            }

        fn_response_parts: list[dict[str, Any]] = []
        for fc in res.function_calls:
            tname = fc.get("name", "")
            targs = fc.get("args", {}) or {}
            tool_out, record = await asyncio.to_thread(tool_registry.execute, tname, targs)
            if isinstance(tool_out, dict) and tool_out.get("requires_confirmation"):
                requires_confirmation = True
            tool_calls.append(record)
            fn_response_parts.append(
                {
                    "functionResponse": {
                        "name": tname,
                        "response": {"result": tool_out},
                    }
                }
            )
        contents.append({"role": "user", "parts": fn_response_parts})

    return {
        "text": "حداکثر مراحل اجرای ابزار به پایان رسید و پاسخ نهایی تکمیل نشد.",
        "input_tokens": total_in,
        "output_tokens": total_out,
        "api_calls": api_calls,
        "tool_calls": tool_calls,
        "requires_confirmation": requires_confirmation,
        "model": last_model,
    }


class ToolAgentPattern(BaseLLMPattern):
    name = "tool_agent"

    async def execute(
        self,
        request: LLMChatRequest,
        gateway: GeminiGateway,
        tool_registry: ToolRegistry,
    ) -> LLMChatResponse:
        t0 = time.perf_counter()
        stt_note = build_stt_warning_note(request.stt_metadata)
        loop_res = await run_tool_loop(
            request=request,
            gateway=gateway,
            tool_registry=tool_registry,
            stt_note=stt_note,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        warnings = list(request.stt_metadata.warnings) if request.stt_metadata else []

        return LLMChatResponse(
            request_id=request.request_id,
            session_id=request.session_id,
            status="ok",
            language=request.language,
            pattern="tool_agent",
            route=None,
            text=loop_res["text"],
            spoken_text=format_for_speech(loop_res["text"]),
            requires_confirmation=bool(loop_res.get("requires_confirmation", False)),
            tool_calls=loop_res["tool_calls"],
            warnings=warnings,
            error_code=None,
            usage=TokenUsage(
                input_tokens=loop_res["input_tokens"],
                output_tokens=loop_res["output_tokens"],
                api_calls=loop_res["api_calls"],
            ),
            processing_time_ms=elapsed_ms,
            model_info=ModelInfo(provider="gemini", model=loop_res["model"]),
        )
