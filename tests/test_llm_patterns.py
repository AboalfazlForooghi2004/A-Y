import json
from fastapi.testclient import TestClient
import httpx

from TerminalLLM.service.app import create_app
from TerminalLLM.service.config import LLMConfig
from TerminalLLM.service.gateway import GeminiGateway
from TerminalLLM.service.tools.calculator import safe_eval_math
from TerminalLLM.service.tools.datetime_tool import gregorian_to_jalali
from TerminalLLM.service.tools.unit_converter import convert_units


def test_real_tools():
    assert safe_eval_math("(۱۲۵۰ * ۲) + ۵۰۰") == 3000
    assert gregorian_to_jalali(2026, 12, 3) == (1405, 9, 12)
    assert convert_units(3.5, "کیلومتر", "متر") == 3500.0
    assert convert_units(100, "c", "f") == 212.0


def test_selectable_patterns_and_unified_contract():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        sys_txt = body["systemInstruction"]["parts"][0]["text"]
        # Routing classifier call
        if "مسیریاب داخلی" in sys_txt:
            return httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": '{"route": "tool_required"}'}]}}],
                    "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 8},
                },
            )
        # Tool agent call 1: emit functionCall if tools declared and last msg has no functionResponse
        last_parts = body["contents"][-1]["parts"]
        if body.get("tools") and not any("functionResponse" in p for p in last_parts):
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "calculator",
                                            "args": {"expression": "12 * 5"},
                                        }
                                    }
                                ]
                            }
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 80, "candidatesTokenCount": 15},
                },
            )
        # Final answer
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "**پاسخ**: مقدار ۶۰ است."}]}}],
                "usageMetadata": {"promptTokenCount": 90, "candidatesTokenCount": 12},
            },
        )

    cfg = LLMConfig(
        host="127.0.0.1",
        port=8002,
        provider="gemini",
        gemini_api_key="fake-key-for-test",
        gemini_model="gemini-test-model",
        timeout_seconds=10.0,
        max_retries=1,
        default_pattern="single_call",
        api_token="",
        log_level="WARNING",
    )
    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    gateway = GeminiGateway(cfg, client=async_client)

    with TestClient(create_app(config=cfg, gateway=gateway)) as client:
        # 1. Default (single_call)
        r1 = client.post("/v1/chat", json={"request_id": "r1", "session_id": "s1", "text": "سلام"})
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["pattern"] == "single_call"
        assert d1["route"] is None
        assert d1["usage"]["api_calls"] == 1
        assert "**" not in d1["spoken_text"]

        # 2. Routing -> tool_required -> executes calculator
        r2 = client.post(
            "/v1/chat",
            json={"request_id": "r2", "session_id": "s1", "text": "۱۲ ضربدر ۵", "pattern": "routing"},
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["pattern"] == "routing"
        assert d2["route"] == "tool_required"
        assert len(d2["tool_calls"]) == 1
        assert d2["tool_calls"][0]["result"]["result"] == 60
        assert d2["usage"]["api_calls"] == 3

        # 3. Tool Agent directly
        r3 = client.post(
            "/v1/chat",
            json={"request_id": "r3", "session_id": "s1", "text": "۱۲ ضربدر ۵", "pattern": "tool_agent"},
        )
        assert r3.status_code == 200
        d3 = r3.json()
        assert d3["pattern"] == "tool_agent"
        assert d3["route"] is None
        assert d3["tool_calls"][0]["name"] == "calculator"
        assert d3["usage"]["api_calls"] == 2
