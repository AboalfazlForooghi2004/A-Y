"""Canonical Pydantic v2 API contracts and JSON Schema exporter."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

LLMPattern = Literal["single_call", "routing", "tool_agent"]
LLMRoute = Literal["general_question", "reasoning", "tool_required", "clarification_required"]
ValidationStatus = Literal["no_warning", "needs_review", "no_transcript"]
PipelineStatus = Literal["ok", "clarification_required", "no_speech", "partial_ok", "error"]
DecisionAction = Literal[
    "proceed_to_llm",
    "re_record",
    "clarify_stt",
    "degraded_text_only",
    "error",
]


class ModelInfo(BaseModel):
    provider: str
    model: str | None = None
    device: str | None = None
    compute_type: str | None = None


class SystemMetrics(BaseModel):
    cpu_percent: float | None = None
    ram_used_mb: float | None = None
    ram_total_mb: float | None = None
    process_rss_mb: float | None = None


class HealthResponse(BaseModel):
    status: Literal["ready", "not_ready", "degraded"]
    service: str
    version: str = "2.0.0"
    uptime_seconds: float = 0.0
    model_info: ModelInfo | None = None
    system: SystemMetrics | None = None
    dependencies: dict[str, str] = Field(default_factory=dict)


class LowConfidenceWord(BaseModel):
    word: str
    probability: float


class STTMetadata(BaseModel):
    validation_status: ValidationStatus = "no_warning"
    warnings: list[str] = Field(default_factory=list)
    low_confidence_words: list[LowConfidenceWord] = Field(default_factory=list)
    ambiguous_numbers: list[str] = Field(default_factory=list)


class STTResponse(BaseModel):
    request_id: str
    text: str
    raw_text: str
    language: str = "fa"
    status: Literal["ok", "no_speech"]
    model: str
    device: str
    compute_type: str
    audio_seconds: float
    segments: list[dict[str, Any]] = Field(default_factory=list)
    validation_status: ValidationStatus
    warnings: list[str] = Field(default_factory=list)
    low_confidence_words: list[LowConfidenceWord] = Field(default_factory=list)
    ambiguous_numbers: list[str] = Field(default_factory=list)
    max_token_run: int = 0
    timing: dict[str, float] = Field(default_factory=dict)
    processing_time_ms: float | None = None
    model_info: ModelInfo | None = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


EMPLOYEE_SESSION_SECONDS = 8 * 60 * 60


class EmployeeLoginRequest(BaseModel):
    employee_id: str = Field(min_length=1, max_length=32)


class LLMChatRequest(BaseModel):
    request_id: str
    session_id: str
    text: str = Field(..., min_length=1)
    language: str = "fa"
    pattern: LLMPattern | None = None
    employee_id: str | None = None
    stt_metadata: STTMetadata | None = None
    history: list[ChatMessage] = Field(default_factory=list)


class ToolCallRecord(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: Any = None
    duration_ms: float = 0.0
    success: bool = True


class TokenUsage(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    api_calls: int | None = None


class LLMChatResponse(BaseModel):
    request_id: str
    session_id: str
    status: Literal["ok", "error"]
    language: str = "fa"
    pattern: LLMPattern
    route: LLMRoute | None = None
    text: str
    spoken_text: str
    requires_confirmation: bool = False
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error_code: str | None = None
    usage: TokenUsage = Field(default_factory=TokenUsage)
    processing_time_ms: float | None = None
    model_info: ModelInfo


class TTSSynthesizeRequest(BaseModel):
    request_id: str
    text: str = Field(..., min_length=1)
    language: str = "fa"
    voice: str | None = None
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    response_format: Literal["wav", "json_base64"] = "wav"


class TTSSynthesizeJSONResponse(BaseModel):
    request_id: str
    status: Literal["ok", "error"]
    language: str = "fa"
    audio_base64: str | None = None
    audio_format: str = "audio/wav"
    duration_seconds: float = 0.0
    normalized_text: str = ""
    processing_time_ms: float | None = None
    model_info: ModelInfo


class VoiceTurnDecision(BaseModel):
    action: DecisionAction
    reason: str
    used_fallback: dict[str, bool] = Field(default_factory=lambda: {"tts": False})


class VoiceTurnTTSResult(BaseModel):
    status: Literal["ok", "unavailable", "skipped"]
    audio_url: str | None = None
    audio_format: str | None = None
    audio_base64: str | None = None
    duration_seconds: float | None = None
    processing_time_ms: float | None = None
    model_info: ModelInfo | None = None


class VoiceTurnResponse(BaseModel):
    request_id: str
    session_id: str
    status: PipelineStatus
    degraded_mode: bool = False
    language: str = "fa"
    decision: VoiceTurnDecision
    stt: dict[str, Any] | None = None
    llm: LLMChatResponse | None = None
    tts: VoiceTurnTTSResult | None = None
    warnings: list[str] = Field(default_factory=list)
    error_code: str | None = None
    timing_ms: dict[str, float] = Field(default_factory=dict)


EXPORTABLE_MODELS: dict[str, type[BaseModel]] = {
    "HealthResponse": HealthResponse,
    "STTResponse": STTResponse,
    "LLMChatRequest": LLMChatRequest,
    "LLMChatResponse": LLMChatResponse,
    "TTSSynthesizeRequest": TTSSynthesizeRequest,
    "TTSSynthesizeJSONResponse": TTSSynthesizeJSONResponse,
    "VoiceTurnResponse": VoiceTurnResponse,
}


def export_json_schemas(output_dir: Path) -> list[Path]:
    """Write JSON Schema files for all shared API contracts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, model_cls in EXPORTABLE_MODELS.items():
        path = output_dir / f"{name}.schema.json"
        path.write_text(
            json.dumps(model_cls.model_json_schema(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        written.append(path)
    return written
