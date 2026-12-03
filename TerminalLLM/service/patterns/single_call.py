"""Pattern 1: Single Call (Baseline) for general-purpose Persian assistant."""
from __future__ import annotations

import time

from ..gateway import GeminiGateway
from ..schemas import LLMChatRequest, LLMChatResponse, ModelInfo, TokenUsage
from ..speech_formatter import format_for_speech
from ..tools.base import ToolRegistry
from .base import BaseLLMPattern, build_contents, build_stt_warning_note, build_system_prompt


class SingleCallPattern(BaseLLMPattern):
    name = "single_call"

    async def execute(
        self,
        request: LLMChatRequest,
        gateway: GeminiGateway,
        tool_registry: ToolRegistry,
    ) -> LLMChatResponse:
        t0 = time.perf_counter()
        system_prompt = build_system_prompt(
            build_stt_warning_note(request.stt_metadata),
            employee_id=request.employee_id,
        )
        contents = build_contents(request.history, request.text)

        res = await gateway.generate(
            system_prompt=system_prompt,
            contents=contents,
            temperature=0.2,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        warnings = list(request.stt_metadata.warnings) if request.stt_metadata else []

        return LLMChatResponse(
            request_id=request.request_id,
            session_id=request.session_id,
            status="ok",
            language=request.language,
            pattern="single_call",
            route=None,
            text=res.text,
            spoken_text=format_for_speech(res.text),
            requires_confirmation=False,
            tool_calls=[],
            warnings=warnings,
            error_code=None,
            usage=TokenUsage(
                input_tokens=res.input_tokens,
                output_tokens=res.output_tokens,
                api_calls=1,
            ),
            processing_time_ms=elapsed_ms,
            model_info=ModelInfo(provider="gemini", model=res.model),
        )
