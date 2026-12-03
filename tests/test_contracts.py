import json
from pathlib import Path
import tempfile

from shared.logging_utils import redact_secrets
from shared.schemas import (
    LLMChatRequest,
    LLMChatResponse,
    ModelInfo,
    TokenUsage,
    TTSSynthesizeRequest,
    export_json_schemas,
)


def test_llm_contract_and_patterns():
    for pat in ("single_call", "routing", "tool_agent"):
        req = LLMChatRequest(
            request_id="req-001",
            session_id="sess-001",
            text="سلام",
            pattern=pat,
        )
        assert req.pattern == pat

    resp = LLMChatResponse(
        request_id="req-001",
        session_id="sess-001",
        status="ok",
        pattern="tool_agent",
        route=None,
        text="نتیجه ۴ است.",
        spoken_text="نتیجه چهار است.",
        usage=TokenUsage(input_tokens=10, output_tokens=5, api_calls=1),
        processing_time_ms=123.4,
        model_info=ModelInfo(provider="gemini", model="gemini-3.1-flash-lite"),
    )
    dumped = resp.model_dump()
    assert dumped["pattern"] == "tool_agent"
    assert dumped["model_info"]["provider"] == "gemini"


def test_tts_request_validation():
    req = TTSSynthesizeRequest(request_id="req-1", text="سلام دنیا", response_format="wav")
    assert req.speed == 1.0


def test_secret_redaction():
    fake_gcp = "AIzaSy" + "DummyKeyValue12345678901234"
    sample = f"Authorization: Bearer secret-token-123 ?key={fake_gcp}"
    redacted = redact_secrets(sample)
    assert "secret-token-123" not in redacted
    assert fake_gcp not in redacted


def test_export_json_schemas():
    with tempfile.TemporaryDirectory() as tmp:
        files = export_json_schemas(Path(tmp))
        assert len(files) >= 6
        for f in files:
            parsed = json.loads(f.read_text(encoding="utf-8"))
            assert "properties" in parsed
